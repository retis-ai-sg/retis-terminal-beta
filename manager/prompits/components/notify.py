"""A desktop notification on this computer, shown by the program that manages the user's components.

The text goes to the operating system's own notifier as arguments or environment values, never as script source, so
nothing in it runs: `osascript` with `on run argv` on macOS, a PowerShell balloon read from the environment on Windows,
and `notify-send` on Linux. Linux under Windows (WSL) has no notifier of its own, so there the same PowerShell balloon is
shown on the Windows desktop, its text passed through WSLENV. Each is started and left to finish on its own; a missing
notifier shows nothing.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess

TITLE_LIMIT, BODY_LIMIT, SUBTITLE_LIMIT = 80, 240, 60
CONTROL = re.compile(r'[\x00-\x1f\x7f]+')
# macOS: the values are the script's arguments.
MAC = ['osascript', '-e', 'on run argv', '-e',
       'display notification (item 3 of argv) with title (item 1 of argv) subtitle (item 2 of argv)', '-e', 'end run']
# Windows: a balloon from a short-lived tray icon, its text read from the environment.
WINDOWS = ('Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; '
           '$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; '
           '$n.Text = $env:COMPONENT_NOTE_SUBTITLE; $n.Visible = $true; '
           '$n.ShowBalloonTip(10000, $env:COMPONENT_NOTE_TITLE, $env:COMPONENT_NOTE_BODY, "Info"); '
           'Start-Sleep -Seconds 8; $n.Dispose()')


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
        crossing = ':'.join(key + '/u' for key in NOTE_VALUES)
        windows = shutil.which('powershell.exe') or WSL_POWERSHELL
        return [([windows, *balloon], {**values, 'WSLENV': ':'.join(filter(None, (environ.get('WSLENV'), crossing)))}), linux]
    return []


def command(title: str, body: str, subtitle: str = '', *, system: str | None = None, wsl: bool | None = None):
    """(argv, extra environment) that shows the notification on this system first, or None where there is no notifier."""
    planned = commands(title, body, subtitle, system=system, wsl=wsl)
    return planned[0] if planned else None


def show(title: str, body: str, subtitle: str = '', *, system: str | None = None, wsl: bool | None = None,
         start=subprocess.Popen) -> bool:
    """Show it; True once a notifier started (the next is tried when one isn't there). The notifier runs on its own, its
    output discarded."""
    for argv, extra in commands(title, body, subtitle, system=system, wsl=wsl):
        try:
            start(argv, env={**os.environ, **extra} if extra else None, stdin=subprocess.DEVNULL,
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        except OSError:
            continue
        return True
    return False
