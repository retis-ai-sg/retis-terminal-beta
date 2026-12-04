"""A desktop notification on this computer, shown by the program that manages the user's components.

The text goes to the operating system's own notifier as arguments or environment values, never as script source, so
nothing in it runs: `osascript` with `on run argv` on macOS, a PowerShell balloon read from the environment on Windows,
and `notify-send` on Linux. Each is started and left to finish on its own; a missing notifier shows nothing.
"""
from __future__ import annotations

import os
import platform
import re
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


def plain(text, limit: int) -> str:
    """One line of text: control characters become spaces, cut to `limit`."""
    return CONTROL.sub(' ', str(text or '')).strip()[:limit]


def command(title: str, body: str, subtitle: str = '', *, system: str | None = None):
    """(argv, extra environment) that shows the notification on this system, or None where there is no notifier."""
    title, body, subtitle = plain(title, TITLE_LIMIT), plain(body, BODY_LIMIT), plain(subtitle, SUBTITLE_LIMIT)
    name = system or platform.system()
    if name == 'Darwin':
        return [*MAC, title, subtitle, body], {}
    if name == 'Windows':
        return (['powershell', '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-Command', WINDOWS],
                {'COMPONENT_NOTE_TITLE': title, 'COMPONENT_NOTE_BODY': body, 'COMPONENT_NOTE_SUBTITLE': subtitle[:63]})
    if name == 'Linux':
        return ['notify-send', '--app-name=' + (subtitle or 'Notification'), title, body], {}
    return None


def show(title: str, body: str, subtitle: str = '', *, system: str | None = None, start=subprocess.Popen) -> bool:
    """Show it; True once the notifier started. The notifier runs on its own, its output discarded."""
    planned = command(title, body, subtitle, system=system)
    if planned is None:
        return False
    argv, extra = planned
    try:
        start(argv, env={**os.environ, **extra} if extra else None, stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        return False
    return True
