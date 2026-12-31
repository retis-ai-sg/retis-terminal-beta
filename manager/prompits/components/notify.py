"""A desktop notification on this computer, shown by the program that manages the user's components.

The text goes to the operating system's own notifier as arguments or environment values, never as script source, so
nothing in it runs: `osascript` with `on run argv` on macOS, a PowerShell balloon read from the environment on Windows,
and `notify-send` on Linux. Linux under Windows (WSL) has no notifier of its own, so there the same PowerShell balloon is
shown on the Windows desktop, its text passed through WSLENV. A notifier counts as having shown it only when it said so (the
balloon) or didn't end with an error (the others); one that is missing or failed shows nothing, and the next is tried.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading

TITLE_LIMIT, BODY_LIMIT, SUBTITLE_LIMIT = 80, 240, 60
CONTROL = re.compile(r'[\x00-\x1f\x7f]+')
# macOS: the values are the script's arguments.
MAC = ['osascript', '-e', 'on run argv', '-e',
       'display notification (item 3 of argv) with title (item 1 of argv) subtitle (item 2 of argv)', '-e', 'end run']
# Windows: a balloon from a short-lived tray icon, its text read from the environment. It writes SHOWN once the balloon is
# up; any error ends it before that (PowerShell alone would go on, and exit 0).
SHOWN = 'balloon-shown'
WINDOWS = ('$ErrorActionPreference = "Stop"; Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; '
           '$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; '
           '$n.Text = $env:COMPONENT_NOTE_SUBTITLE; $n.Visible = $true; '
           '$n.ShowBalloonTip(10000, $env:COMPONENT_NOTE_TITLE, $env:COMPONENT_NOTE_BODY, "Info"); '
           f'[Console]::Out.WriteLine("{SHOWN}"); [Console]::Out.Flush(); '
           'Start-Sleep -Seconds 8; $n.Dispose()')


CONFIRM_SECONDS = 6.0  # for the balloon to say it is up; PowerShell needs about a second
EXIT_SECONDS = 2.0  # for another notifier to end with an error
# WSL: Windows' own PowerShell, found on the path Windows adds, else where Windows keeps it; the values cross with WSLENV.
WSL_POWERSHELL = '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
NOTE_VALUES = ('COMPONENT_NOTE_TITLE', 'COMPONENT_NOTE_BODY', 'COMPONENT_NOTE_SUBTITLE')


def on_wsl(environ=os.environ, release: str | None = None) -> bool:
    """Whether this Linux runs under Windows (WSL)."""
    if environ.get('WSL_DISTRO_NAME') or environ.get('WSL_INTEROP'):
        return True
    if release is None:
        try:
            with open('/proc/sys/kernel/osrelease', encoding='utf-8') as file:
                release = file.read()
        except OSError:
            return False
    return 'microsoft' in release.lower()


def plain(text, limit: int) -> str:
    """One line of text: control characters become spaces, cut to `limit`."""
    return CONTROL.sub(' ', str(text or '')).strip()[:limit]


def commands(title: str, body: str, subtitle: str = '', *, system: str | None = None, wsl: bool | None = None,
             environ=os.environ) -> list:
    """Each (argv, extra environment) that may show the notification on this system, the first to try first; [] where
    there is no notifier. `wsl` says whether a Linux runs under Windows (found out when neither it nor `system` is given)."""
    title, body, subtitle = plain(title, TITLE_LIMIT), plain(body, BODY_LIMIT), plain(subtitle, SUBTITLE_LIMIT)
    name = system or platform.system()
    values = dict(zip(NOTE_VALUES, (title, body, subtitle[:63])))
    balloon = ['-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-Command', WINDOWS]
    if name == 'Darwin':
        return [([*MAC, title, subtitle, body], {})]
    if name == 'Windows':
        return [(['powershell', *balloon], values)]
    if name == 'Linux':
        linux = (['notify-send', '--app-name=' + (subtitle or 'Notification'), title, body], {})
        if not (wsl if wsl is not None else system is None and on_wsl(environ)):
            return [linux]
        crossing = ':'.join(key + '/w' for key in NOTE_VALUES)  # /w: from WSL to Windows (/u is the other way)
        windows = shutil.which('powershell.exe') or WSL_POWERSHELL
        return [([windows, *balloon], {**values, 'WSLENV': ':'.join(filter(None, (environ.get('WSLENV'), crossing)))}), linux]
    return []


def command(title: str, body: str, subtitle: str = '', *, system: str | None = None, wsl: bool | None = None):
    """(argv, extra environment) that shows the notification on this system first, or None where there is no notifier."""
    planned = commands(title, body, subtitle, system=system, wsl=wsl)
    return planned[0] if planned else None


def _folder(argv: list) -> str | None:
    """Where to start a notifier: Windows' PowerShell from its own folder under WSL, since Windows refuses to start a
    program from a folder on the Linux drive ("Invalid argument"); any other, where this program runs."""
    return os.path.dirname(argv[0]) if argv[0].startswith('/') and argv[0].endswith('powershell.exe') else None


def _said_shown(process) -> bool:
    """Whether the balloon's PowerShell said it is up, within CONFIRM_SECONDS. It then finishes on its own."""
    said, answered = [], threading.Event()

    def read() -> None:
        try:
            said.append(process.stdout.readline())
        except (OSError, ValueError):
            pass
        answered.set()
        process.wait()  # so it doesn't stay behind as a finished process
        process.stdout.close()

    threading.Thread(target=read, name='notifier', daemon=True).start()
    if not answered.wait(CONFIRM_SECONDS):
        process.kill()
        return False
    return bool(said) and SHOWN.encode() in said[0]


def _no_error(process) -> bool:
    """Whether a notifier ended well, or still runs after EXIT_SECONDS."""
    try:
        return process.wait(timeout=EXIT_SECONDS) == 0
    except subprocess.TimeoutExpired:
        threading.Thread(target=process.wait, name='notifier', daemon=True).start()
        return True


def show(title: str, body: str, subtitle: str = '', *, system: str | None = None, wsl: bool | None = None,
         start=subprocess.Popen) -> bool:
    """Show it; True once a notifier showed it, as far as it can say (the next is tried when one isn't there or fails)."""
    for argv, extra in commands(title, body, subtitle, system=system, wsl=wsl):
        balloon = argv[-1] == WINDOWS
        try:
            process = start(argv, env={**os.environ, **extra} if extra else None, cwd=_folder(argv), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE if balloon else subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        except OSError:
            continue
        if _said_shown(process) if balloon else _no_error(process):
            return True
    return False
