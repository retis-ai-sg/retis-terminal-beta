"""Which saved versions of a Terminal window's workspace stay in its history, and each version's picture.

Every workspace save keeps the version it replaces as a `workspace-revision` record (store.py). Without a limit
those records only grew: one window kept 1,534 versions. After each save the window keeps:

- every minute's last version for the last 10 minutes,
- every hour's last version for the last 24 hours,
- the last version of each of its most recent N ten-minute periods, days, weeks and months that had a save, with N
  chosen in Terminal settings (`workspaceHistory`) per account and Terminal window.

Everything else, and the picture taken of it, is deleted. Days, weeks and months follow this computer's clock.

Each version also records, when it is saved, the name of the workspace the window showed and how many pages it had
(Alvin, 2026-12-16, "Name, pages, seconds"), so the history can tell versions of different
workspaces apart without reading them. The record is part of the saved version, so it goes when the version goes.
Versions saved before this have none, and the history shows what they have.

Each picture also records which sources it shows (Alvin, "Add the terms check (Recommended)"): the source of every result
the window's Browser windows held, the sources a processor drew one from, and the source of every live stream a view on
them got, from the Terminal's own record of those windows (`shown`), never from the page. An AI app gets a picture only
when those sources' terms allow it (mcp_access.py workspace_history); one kept before this records none and is withheld
from AI apps. The person's own history shows every picture.
"""
import json
import time
from datetime import date

from fastapi import HTTPException

REVISION = 'workspace-revision'
SHOT = 'workspace-shot'
TIERS = ('tenMinute', 'daily', 'weekly', 'monthly')
DEFAULTS = {'tenMinute': 6, 'daily': 7, 'weekly': 4, 'monthly': 6}
MOST = 999
# Fixed by the person's request: every minute for the last 10 minutes, every hour for the last 24 hours.
MINUTE_SPAN = 600
HOUR_SPAN = 86_400
SHOT_WIDTH, SHOT_HEIGHT = 640, 400
NAME_LIMIT = 120


def summary(document):
    """{workspace, pages} of the workspace a saved document shows: its name and how many pages (Browsers) it has."""
    workspaces = document.get('workspaces') if isinstance(document, dict) else None
    if not isinstance(workspaces, list) or not workspaces:
        return {}
    shown = next((w for w in workspaces if isinstance(w, dict) and w.get('id') == document.get('activeWorkspaceId')), None)
    shown = shown if shown is not None else workspaces[0]
    if not isinstance(shown, dict):
        return {}
    name = ' '.join(str(shown.get('name') or '').split())[:NAME_LIMIT]
    browsers = shown.get('browsers')
    return {**({'workspace': name} if name else {}), 'pages': len(browsers) if isinstance(browsers, list) else 0}


def summaries(store, owner, key):
    """{revision: summary} of this window's kept versions and its current one, read without their documents."""
    found = {}
    with store.connect() as db:
        rows = db.execute("SELECT kind, id, revision, json_extract(payload, '$.summary') AS summary FROM documents "
                          "WHERE owner=? AND ((kind=? AND id>? AND id<?) OR (kind='workspace-state' AND id=?))",
                          (owner, REVISION, key + ':', key + ';', key)).fetchall()
    for row in rows:
        if row['kind'] == REVISION:
            suffix = row['id'][len(key) + 1:]
            if not suffix.isdigit():
                continue
            revision = int(suffix)
        else:
            revision = row['revision']
        try:
            value = json.loads(row['summary']) if row['summary'] else None
        except ValueError:
            value = None
        if isinstance(value, dict):
            entry = {}
            if isinstance(value.get('workspace'), str) and value['workspace'].strip():
                entry['workspace'] = value['workspace'][:NAME_LIMIT]
            if type(value.get('pages')) is int and value['pages'] >= 0:
                entry['pages'] = value['pages']
            if entry:
                found[revision] = entry
    return found


def validate(value):
    """The four counts a person chose; each a whole number from 0 (keep none) to 999."""
    if not isinstance(value, dict) or set(value) - set(TIERS):
        raise HTTPException(422, 'Workspace history keeps ten-minute, daily, weekly and monthly versions only.')
    for name, count in value.items():
        if type(count) is not int or not 0 <= count <= MOST:
            raise HTTPException(422, 'Each workspace history count must be a whole number from 0 to 999.')
    return {**DEFAULTS, **value}


def policy(store, owner, key):
    """The counts saved for this window (or the account's preferences outside a window), defaults otherwise."""
    record_id = key if key.startswith('window.') else 'preferences'
    try:
        chosen = store.get(owner, 'settings', record_id).get('workspaceHistory')
    except HTTPException:
        chosen = None
    return {**DEFAULTS, **(chosen if isinstance(chosen, dict) else {})}


def _buckets(stamp):
    local = time.localtime(stamp)
    day = (local.tm_year, local.tm_yday)
    return {
        'minute': (*day, local.tm_hour, local.tm_min),
        'hour': (*day, local.tm_hour),
        'tenMinute': (*day, local.tm_hour, local.tm_min // 10),
        'daily': day,
        'weekly': date(local.tm_year, local.tm_mon, local.tm_mday).isocalendar()[:2],
        'monthly': (local.tm_year, local.tm_mon),
    }


def kept(revisions, counts, now=None):
    """The revision numbers to keep from `revisions`, a list of (revision, saved time) pairs.

    Each kept version is the last one saved in its minute, hour, ten-minute period, day, week or month.
    """
    now = time.time() if now is None else now
    ordered = sorted(revisions, key=lambda item: (item[1], item[0]), reverse=True)
    keep, seen = set(), {name: set() for name in ('minute', 'hour', *TIERS)}
    for revision, stamp in ordered:
        age = now - stamp
        for name, bucket in _buckets(stamp).items():
            if bucket in seen[name]:
                continue
            if name == 'minute' and age >= MINUTE_SPAN or name == 'hour' and age >= HOUR_SPAN:
                continue
            if name in TIERS and len(seen[name]) >= counts.get(name, 0):
                continue
            seen[name].add(bucket)
            keep.add(revision)
    return keep


def prune(store, owner, key, now=None):
    """Delete the versions of this window's workspace (and their pictures) that the rules above no longer keep."""
    rows = store.revision_times(owner, REVISION, key)
    keep = kept([(revision, stamp) for _, revision, stamp in rows], policy(store, owner, key), now)
    gone = [record_id for record_id, revision, _ in rows if revision not in keep]
    try:
        current = store.get(owner, 'workspace-state', key)['revision']
    except HTTPException:
        current = None
    pictures = [record_id for record_id, revision, _ in store.revision_times(owner, SHOT, key)
                if revision != current and revision not in keep]
    store.delete_ids(owner, REVISION, gone)
    store.delete_ids(owner, SHOT, pictures)
    return len(gone)


def prune_all(store, now=None):
    """Apply each window's rules to every window, so windows that no longer save also shed old versions."""
    return sum(prune(store, owner, key, now) for owner, key in store.revision_keys(REVISION))


def picture(value):
    """A history picture: a JPEG of at most 640 × 400, re-encoded so no metadata is kept."""
    from .workspace_previews import raster
    image = raster(value)
    if image['width'] > SHOT_WIDTH or image['height'] > SHOT_HEIGHT:
        raise HTTPException(422, 'A workspace history picture is at most 640 × 400.')
    return {'image': image['image'], 'width': image['width'], 'height': image['height']}


def _provenance(value):
    """One result's source as a picture records it: the agent, the name its provenance gives, and the sources a
    processor drew it from. Ids and names only, never a value."""
    if not isinstance(value, dict):
        return None
    agent = value.get('agentId') if isinstance(value.get('agentId'), str) and value.get('agentId') else None
    named = (value.get('source') or {}).get('name') if isinstance(value.get('source'), dict) else None
    drawn = [{'agentId': entry['agentId'], **({'sourceId': entry['sourceId']} if isinstance(entry.get('sourceId'), str) else {})}
             for entry in value.get('drawnFrom') or [] if isinstance(entry, dict) and isinstance(entry.get('agentId'), str) and entry['agentId']]
    if not agent and not drawn:
        return None
    return {**({'agentId': agent} if agent else {}), **({'name': str(named)[:120]} if isinstance(named, str) and named else {}),
            **({'drawnFrom': drawn} if drawn else {})}


def shown(children):
    """The sources the open Browser windows `children` show, from the Terminal's own record of them: each result's
    provenance (as capture_window reads it, mcp_access.py) and each live stream's source (browser/live.py)."""
    found = {}
    for child in children:
        snapshot = getattr(child, 'snapshot', None)
        content = snapshot.get('content') if isinstance(snapshot, dict) and isinstance(snapshot.get('content'), dict) else {}
        records = [_provenance(result.get('provenance')) for result in (content.get('results') or {}).values() if isinstance(result, dict)]
        hub = getattr(getattr(child, 'broker', None), 'live_hub', None)
        for (owner, _), entry in list((getattr(hub, 'entries', None) or {}).items()):
            if owner == id(child):
                records += [_provenance({'agentId': stream.get('source')}) for stream in (entry.get('streams') or {}).values()
                            if isinstance(stream, dict)]
        for record in records:
            if record:
                found[json.dumps(record, sort_keys=True)] = record
    return list(found.values())


def merged(*lists):
    """Every source any of these records names, once."""
    return list({json.dumps(record, sort_keys=True): record for records in lists for record in records or []}.values())


class Shown:
    """What a window's Browser windows showed when it last saved, kept in memory until its picture comes: a window
    closed or changed after the save but before the picture is filed still counts (when in doubt, a source counts)."""

    def __init__(self):
        self.saved = {}

    def note(self, owner, key, revision, sources):
        if isinstance(revision, int):
            self.saved[(owner, key)] = (revision, sources)

    def for_picture(self, owner, key, revision, now):
        """The sources a picture of `revision` records: those shown at its save and those shown now."""
        at_save = self.saved.get((owner, key))
        return merged(at_save[1] if at_save and at_save[0] == revision else [], now)
