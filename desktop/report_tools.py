"""What Retis Terminal's problem report keeps from the Terminal's log, and what it removes.

The same rules as the Terminal package's own report command, kept beside the app so the app ships only what
it uses. tests/test_retis_desktop.py checks that both stay the same.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess

SECRET = re.compile(r'(?i)((?:access|refresh|id|session|bearer|api|auth)?[_-]?(?:token|secret|password|cookie|key|authorization)'
                    r'["\']?\s*[:=]\s*["\']?)([^\s"\',;]+)')
LONG = re.compile(r'\b(eyJ[\w-]+\.[\w-]+\.[\w-]+|[A-Za-z0-9+_-]{40,}={0,2})\b')  # no '/', so file paths survive
# Sign-in values a URL carries by name, whatever their length: the Plaza sign-in callback's ?state=…&ticket=…,
# an OAuth ?code=…, and the open address's #local-access=…, also when URL-encoded inside another URL.
PARAMETER = re.compile(r'(?i)((?:[?&#;]|%3F|%26|%23)(?:ticket|state|code|code_verifier|local[-_]access)(?:=|%3D))'
                       r'([^\s&#"\'<>]+)')
IDENTIFIER = re.compile(r'\b(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})\b', re.I)
# Requests an open Terminal repeats every few seconds; they crowd out what happened. Only the ones that worked are left
# out: a failed one (404, 503 and so on) is what a report is for.
POLLING = re.compile(r'"GET /(?:api/ui-version|api/instances/[0-9a-f]{32}(?:/runs)?|health)(?:\?\S*)? HTTP/[\d.]+" (?:2\d\d|304)\b')
# Any of those polls, its route and its status: repeats of a failed one are folded into the latest (fold_failed_polls).
POLL = re.compile(r'"GET /(api/ui-version|api/instances/[0-9a-f]{32}(?:/runs)?|health)(?:\?\S*)? HTTP/[\d.]+" (\d{3})\b')
# Successful requests for the page's own files: opening the Terminal writes hundreds of them.
STATIC = re.compile(r'"GET /\S+\.(?:js|mjs|css|map|svg|png|jpe?g|gif|webp|ico|woff2?|ttf)(?:\?\S*)? HTTP/[\d.]+" (?:200|304)\b')
# What a report must never lose: warnings, errors and failed requests.
PROBLEM = re.compile(r'\b(?:WARNING|ERROR|CRITICAL|Traceback)\b|" [45]\d\d\b')
# Failed requests the Terminal answers as designed while a window has not signed in: local resources and layouts
# answer 401 until it signs in, and a new tab asks for windows to take up before it exchanges the launch secret,
# so that answers 403. Only these INFO request lines match, never a warning or an error; earlier ones are counted,
# not listed, and every other failed request is listed.
PRE_SIGN_IN = re.compile(r'^(?:\S+ \S+ )?INFO:\s+\S+ - "(?:GET /api/(?:local-resources|catalog)(?:\?\S*)? HTTP/[\d.]+" 401'
                         r'|GET /api/auth/resumable-windows(?:\?\S*)? HTTP/[\d.]+" 403)\b')
# The Terminal's log starts each line with the time it was written (scripts/serve_data_terminal.py).
TIME = re.compile(r'(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)([+-])(\d\d)(\d\d)\b')
# How far the earlier lines reach back from the log's last line with a time.
EARLIER_HOURS = 24
# The Terminal's note that a Plaza trust check was slow, written up to once a minute per layout.
TRUST = re.compile(r'\bWARNING:?\s+Plaza trust: ')


def redact(text):
    """Remove credentials from log lines: values after token/secret/password/cookie/key fields, sign-in URL
    parameters (ticket, state, code, local-access), JWTs and long opaque strings.

    Window, workspace and preview ids become short labels (id-1, id-2, ...), the same label for the same id,
    so lines about one window can still be followed.
    """
    text = re.sub(r'(?i)(bearer\s+)\S+', r'\1[redacted]', text)
    text = SECRET.sub(lambda m: m.group(1)+'[redacted]', text)
    text = PARAMETER.sub(lambda m: m.group(1)+'[redacted]', text)
    text = LONG.sub('[redacted]', text)
    labels = {}
    return IDENTIFIER.sub(lambda m: labels.setdefault(m.group(0).lower(), f'id-{len(labels) + 1}'), text)


def line_time(line):
    """When a log line was written, from the time at its start; None for a line without one, such as a traceback's."""
    match = TIME.match(line)
    if not match:
        return None
    *fields, sign, hours, minutes = match.groups()
    try:
        offset = timedelta(hours=int(hours), minutes=int(minutes))
        return datetime(*map(int, fields), tzinfo=timezone(offset if sign == '+' else -offset))
    except ValueError:
        return None


def fold_failed_polls(lines):
    """Which lines a run of one failed poll (its route and status) folds away, and what its latest line adds.

    A Terminal that is down fails a poll every few seconds: the latest of each run stands for the others and says how
    many and since when, as Plaza trust lines do. A poll of that route that worked ends its run.
    """
    runs, dropped, notes = {}, set(), {}

    def close(key):
        indexes = runs.pop(key)
        if len(indexes) > 1:
            first = TIME.match(lines[indexes[0]])
            since = f' since {first.group(0)}' if first else ''
            notes[indexes[-1]] = f' (and {len(indexes) - 1} earlier failed polls like it{since})'
            dropped.update(indexes[:-1])
    for index, line in enumerate(lines):
        poll = POLL.search(line)
        if not poll:
            continue
        if POLLING.search(line):
            for key in [key for key in runs if key[0] == poll.group(1)]:
                close(key)
        else:
            runs.setdefault(poll.groups(), []).append(index)
    for key in list(runs):
        close(key)
    return dropped, notes


# The most of a log a report reads, from its end, and how much at a time: a log kept for weeks can be hundreds of MB,
# and reading one whole took minutes.
READ_LIMIT = 64 * 2**20
READ_BLOCK = 2**20


def last_lines(path, count=400, hours=EARLIER_HOURS, limit=READ_LIMIT, block=READ_BLOCK):
    """A log's last lines, read from its end `block` bytes at a time, and whether `limit` cut them short.

    Reading stops at the log's start, once the earliest line with a time is more than `hours` older than the newest
    and at least `count` lines aren't routine requests, or after `limit` bytes. Only whole lines are kept: the first,
    partial, line of what was read is left out unless it is the log's own first line.
    """
    with open(path, 'rb') as log:
        size = position = log.seek(0, 2)
        data, cut, newest, oldest, kept, enough = b'', 0, None, None, 0, False
        while position > 0 and size - position < limit and not enough:
            step = min(block, position, limit - (size - position))
            position -= step
            log.seek(position)
            data = log.read(step) + data
            start = data.find(b'\n') + 1 if position else 0
            if position and not start:
                cut += step  # still inside one line
                continue
            # The Terminal writes its log in UTF-8; Windows would otherwise read it in its own code page.
            for line in reversed(data[start:cut + step].decode('utf-8', errors='replace').splitlines()):
                written = line_time(line)
                newest = newest or written
                oldest = written or oldest
                kept += not (POLLING.search(line) or STATIC.search(line))
            cut = start
            enough = (kept >= count and newest is not None and oldest is not None
                      and newest - oldest > timedelta(hours=hours))
    return data[cut:].decode('utf-8', errors='replace').splitlines(), position > 0 and not enough


def log_tail(path, count=400, earlier=100, hours=EARLIER_HOURS):
    """A log's last `count` lines without routine requests (polling that worked, static files), how many routine
    lines were left out, the warnings, errors and failed requests from before those lines, and what those cover.
    Repeats of a failed poll are folded into its latest line (fold_failed_polls).

    The earlier lines reach back `hours` from the log's last line with a time, so a log kept for weeks shows its
    latest day. A line without a time counts as written when the next line with one was. Normal pre-sign-in
    responses (PRE_SIGN_IN) are counted instead of listed, each layout's repeated Plaza trust lines are folded
    into its latest, and the latest `earlier` lines are kept. What they cover: 'since', the time they start from
    (None for a log without times), 'found', how many there were before that limit, 'preSignIn', how many
    normal pre-sign-in responses were left out, and 'short', whether READ_LIMIT stopped reading before that (last_lines).
    """
    lines, short = last_lines(path, count, hours)
    times = [line_time(line) for line in lines]
    newest = next((written for written in reversed(times) if written is not None), None)
    cutoff = newest - timedelta(hours=hours) if newest is not None else None
    # Cut short only matters when what was read doesn't reach back to the cutoff; it then covers from its first time.
    first = next((written for written in times if written is not None), None)
    short = short and not (first is not None and cutoff is not None and first <= cutoff)
    reached = first if short and first is not None else cutoff
    recent, after = [], None
    for written in reversed(times):
        after = written if written is not None else after
        recent.append(cutoff is None or after is None or after >= cutoff)
    recent.reverse()
    routine = sum(1 for line in lines if POLLING.search(line) or STATIC.search(line))
    dropped, notes = fold_failed_polls(lines)
    kept = [(line + notes.get(index, ''), fresh) for index, (line, fresh) in enumerate(zip(lines, recent))
            if index not in dropped and not POLLING.search(line) and not STATIC.search(line)]
    problems = [line for line, fresh in kept[:-count] if fresh and PROBLEM.search(line)] if len(kept) > count else []
    pre_sign_in = sum(1 for line in problems if PRE_SIGN_IN.search(line))
    problems = [line for line in problems if not PRE_SIGN_IN.search(line)]
    # Slow Plaza trust checks repeat all day: each layout's latest stands for its others, so other warnings and errors fit.
    layouts = {}
    for index, line in enumerate(problems):
        match = TRUST.search(line)
        if match:
            layouts.setdefault(line[match.end():].split(' \u2014 ', 1)[0], []).append(index)
    folded = set()
    for indexes in layouts.values():
        if len(indexes) > 1:
            since = problems[indexes[0]].split(' WARNING', 1)[0]
            problems[indexes[-1]] += f' (and {len(indexes) - 1} earlier Plaza trust lines for it since {since})'
            folded.update(indexes[:-1])
    problems = [line for index, line in enumerate(problems) if index not in folded]
    covered = {'since': reached.strftime('%Y-%m-%d %H:%M:%S%z') if reached else None, 'found': len(problems),
               'preSignIn': pre_sign_in, 'short': short}
    return [line for line, _ in kept[-count:]], routine, problems[-earlier:], covered


def log_report(name, path):
    """A report's sections for one log: its earlier warnings, errors and failed requests, then its last lines."""
    tail, routine, before, covered = log_tail(path)
    lines = []
    if before:
        shown = (f'{len(before)} line{"s" * (len(before) != 1)}' if len(before) == covered['found']
                 else f'the latest {len(before)} of {covered["found"]} lines')
        reach = f'{READ_LIMIT // 2**20} MB' if covered['short'] else f'{EARLIER_HOURS} hours'
        span = (f"in the log's last {reach} ({shown} since {covered['since']}" if covered['since']
                else f"in the log's last {reach} ({shown}" if covered['short'] else f'in the whole log ({shown}')
        left_out = f"; {covered['preSignIn']} normal pre-sign-in responses (401, 403) left out" if covered['preSignIn'] else ''
        lines += ['', f'## {name}: earlier warnings, errors and failed requests {span}{left_out})', *before]
    left_out = f'; {routine} routine lines (polling, static files) left out' if routine else ''
    return lines + ['', f'## {name} (last {len(tail)} lines{left_out})', *tail]


# A component's lines a report shows: its latest warnings and errors, else its last lines.
COMPONENT_PROBLEMS = 20
COMPONENT_LAST = 10


def pid_running(pid):
    """Whether a process with this id runs, asked without the MAS Manager: psutil where it can be imported, else the
    system's own way (tasklist on Windows, signal 0 elsewhere)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        import psutil
        return psutil.pid_exists(pid)
    except ImportError:
        pass
    if os.name == 'nt':
        try:
            found = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH'], capture_output=True,
                                   encoding='utf-8', errors='replace', timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return f'"{pid}"' in found.stdout
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def component_log(folder, component):
    """A component's latest warnings and errors from its log and the one before it, else its last lines."""
    log = Path(folder) / 'logs' / component / f'{component}.log'
    lines = []
    for path in (log.with_name(log.name + '.1'), log):
        try:
            lines += path.read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError:
            pass
    problems = [line for line in lines if PROBLEM.search(line)]
    return problems[-COMPONENT_PROBLEMS:] if problems else lines[-COMPONENT_LAST:]


def local_components(folder):
    """What the MAS Manager's records in `folder` (its components folder) say of each component, read without the
    MAS Manager: (id, version, state, ports, log lines). The state is running, not running (a process record whose
    process is gone) or stopped (no process record)."""
    try:
        records = json.loads((Path(folder) / 'state.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    found = []
    for component, record in sorted((records.get('components') or {}).items()):
        record, process = record or {}, (records.get('processes') or {}).get(component)
        state = 'stopped' if not process else 'running' if pid_running(process.get('pid')) else 'not running'
        ports = ', '.join(f'{str(name).lstrip("-")} {port}' for name, port in sorted((record.get('ports') or {}).items()))
        found.append((component, record.get('current') or 'no version', state, ports or 'not recorded',
                      component_log(folder, component)))
    return found


def components_report(folder, manager_running):
    """A report's section on this computer's local components: whether the MAS Manager runs, then each component's
    version, state, ports and log lines."""
    lines = ['', '## local components', f'Retis MAS Manager: {"running" if manager_running else "not running"}']
    found = local_components(folder)
    if not found:
        return lines + ['none installed']
    for component, version, state, ports, log in found:
        lines += [f'{component} {version}: {state} \u00b7 ports: {ports}', *(f'  {line}' for line in log)]
    return lines


def components_check(folder):
    """Doctor's check of the local components: passed when every one with a process record runs."""
    found = local_components(folder)
    if not found:
        return ('Local components', True, 'none installed')
    detail = '; '.join(f'{component} {version} {state}' + (f' \u00b7 {ports}' if state == 'running' else '')
                       for component, version, state, ports, _ in found)
    return ('Local components', all(state != 'not running' for _, _, state, _, _ in found), detail)


def state_directories(base):
    """The Terminal's state folder and the folder it keeps for each Plaza it has used."""
    base = Path(base)
    found = [base] if base.is_dir() else []
    if (base / 'plazas').is_dir():
        found += [p for p in (base / 'plazas').iterdir() if p.is_dir()]
    return found
