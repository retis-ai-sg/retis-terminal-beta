#!/usr/bin/env python3
"""Local AssetStorage on this computer: keeps the files its owner chooses to keep, for this computer's Terminal.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). Every asset has the one local owner and stays
private. Its records and files live in --state, outside the program folder, or in the location chosen in Retis MAS
Manager (a folder such as one on an external drive, settle_location); nothing leaves this computer.

    python3 scripts/run_local_asset_storage.py --state <folder> [--port N] [--health-port N]
"""
import argparse
import asyncio
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves
NAME = 'Local AssetStorage'
SITE_CONFIG = ROOT / 'phemacast/configs/asset_storage.pulser'
PULSES = ('asset_put', 'asset_put_part', 'asset_get', 'asset_list', 'asset_update', 'asset_delete', 'asset_usage',
          'asset_rows_put', 'asset_rows_query', 'asset_vectors_put', 'asset_vectors_search', 'asset_graph_put',
          'asset_graph_query', 'asset_stores', 'asset_console')
# What a paired device may do here, as Retis MAS Manager decides it: read what is kept, and store and change it. Where
# each kind is kept (the stores) is its administrators' alone (ADMIN_OPERATIONS, under the Manager's Configure): this
# computer and the owner's own account through Plaza (Alvin, 2026-12-06, permissions plan P2). The view's calls are
# placed by their operation.
READS = ['asset_get', 'asset_list', 'asset_usage', 'asset_rows_query', 'asset_vectors_search', 'asset_graph_query',
         'asset_stores:list', *('asset_console:' + name for name in ('overview', 'list', 'get', 'rows', 'vectors', 'graph'))]
WRITES = ['asset_put', 'asset_put_part', 'asset_update', 'asset_delete', 'asset_rows_put', 'asset_vectors_put',
          'asset_graph_put', 'asset_console:update', 'asset_console:delete']
STORE_CHANGES = ['asset_stores:add', 'asset_stores:change', 'asset_stores:remove',
                 *('asset_console:' + name for name in ('store_add', 'store_change', 'store_remove'))]
PERMISSION_GROUPS = [
    {'name': 'Read files', 'level': 'read', 'description': 'List and read the files, tables, vectors and graphs kept here, and their usage.',
     'operations': READS},
    {'name': 'Store files', 'level': 'write', 'description': 'Store, change and delete files, tables, vectors and graphs here.',
     'operations': WRITES}]
ADMIN_OPERATIONS = list(STORE_CHANGES)
# The user's own disk: a larger store than a site's, and it always leaves room for the computer itself.
LIMITS = {'max_total_bytes': 20 * 1024 ** 3, 'min_free_bytes': 2 * 1024 ** 3}
# What it says beside its row in Retis MAS Manager, in English and Traditional Chinese (prompits.components.health
# `reasons`); {0} is a folder.
SAID = {
    'starting': ('Starting', '啟動中'),
    'unavailable': ('The storage location {0} is not available. Connect its drive, or choose another location in Settings.',
                    '儲存位置 {0} 目前無法使用。請連接它所在的磁碟，或在「設定」中選擇其他位置。'),
    'taken': ('{0} already holds AssetStorage files. Move them away, or choose another location in Settings.',
              '{0} 已有 AssetStorage 的檔案。請先將它們移走，或在「設定」中選擇其他位置。'),
    'moving': ('Moving your files to {0}…', '正在將您的檔案移到 {0}…'),
    'full': ('The disk that holds your files is almost full; nothing new can be kept.', '存放您檔案的磁碟快滿了，無法再保存新的檔案。'),
}


class Said(str):
    """A reason in English, as the health answer's `reason`, carrying the same in Traditional Chinese (`reasons`)."""
    reasons: dict


def said(key, *values):
    english, chinese = SAID[key]
    reason = Said(english.format(*values))
    reason.reasons = {'zh-Hant': chinese.format(*values)}
    return reason


def reasons(reason):
    return getattr(reason, 'reasons', None)


def prepare(state, port):
    from phemacast.network.configure import configure, upgrade, write, use_port
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'asset_storage.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='pulser', execute=True, pulses=list(PULSES))
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    upgrade(document['local_network'])
    limits = document.setdefault('limits', dict(LIMITS))
    # The limits chosen in Retis MAS Manager (prompits.components.settings), in GB.
    from prompits.components import settings as component_settings
    chosen = component_settings.read(state)
    for key, field in (('max_total_bytes', 'max_total_gb'), ('min_free_bytes', 'min_free_gb')):
        value = chosen.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            limits[key] = int(value * 1024 ** 3)
    if isinstance(chosen.get('location'), str):
        document['location'] = chosen['location'].strip()  # the files move there when it starts (settle_location)
    write(path, document)
    return path




# Where the files are kept: the index and the files themselves, in the state folder unless the user chose a location.
STORE_FOLDER = 'Retis AssetStorage'
STORE_ITEMS = ('assets.sqlite', 'assets.sqlite-wal', 'assets.sqlite-shm', 'blobs', 'collections')
STAGING = '.moving'


def store_root(path, document):
    """The folder that holds the index and the files now."""
    return Path(document.get('store_root') or Path(path).parent)


def _same(one, other):
    return os.path.realpath(one) == os.path.realpath(other)


def _remove(folder):
    for name in STORE_ITEMS:
        item = Path(folder) / name
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        elif item.exists() or item.is_symlink():
            item.unlink()


def _finish(old, new):
    """The second half of a move: the copied items take their places, then the old ones go."""
    staging = Path(new) / STAGING
    if staging.is_dir():
        for item in list(staging.iterdir()):
            target = Path(new) / item.name
            if target.is_dir():
                shutil.rmtree(target)
            os.replace(item, target)
        staging.rmdir()
    if not _same(old, new):
        _remove(old)


def unmounted_drive(folder):
    """Whether `folder` sits where drives are mounted (/Volumes, /media, /mnt) while no drive is mounted there: a folder
    left behind by a drive that is not connected, which is on this computer's own disk."""
    folder = Path(os.path.realpath(folder))
    if not folder.parts[1:2] or folder.parts[1] not in ('Volumes', 'media', 'mnt'):
        return False
    place = folder
    while place != place.parent and not os.path.ismount(place):
        place = place.parent
    return place == place.parent  # the nearest mount point is the computer's own disk


def settle_location(path, say=lambda reason: None):
    """Bring the files to the location chosen in Retis MAS Manager: '' once the store can open there, else why not.

    The chosen folder is never created, so a drive that is not connected is said, not replaced by an empty folder on
    this computer's disk. The files are copied into a staging folder first, and the move is recorded before the old copy
    goes, so a move stopped half way finishes at the next start."""
    path = Path(path)
    state = path.parent
    document = json.loads(path.read_text())
    location = (document.get('location') or '').strip()
    if location and (not Path(location).expanduser().is_dir() or unmounted_drive(Path(location).expanduser())):
        return said('unavailable', location)
    current = store_root(path, document)
    if document.get('moved_from'):
        _finish(document['moved_from'], current)
        document.pop('moved_from')
        write_document(path, document)
    wanted = Path(location).expanduser() / STORE_FOLDER if location else state
    if _same(current, wanted):
        return ''
    present = [name for name in STORE_ITEMS if (current / name).exists()]
    if present and any((wanted / name).exists() for name in STORE_ITEMS):
        return said('taken', wanted)
    if present:
        say(said('moving', wanted))
        wanted.mkdir(exist_ok=True)
        staging = wanted / STAGING
        if staging.exists():
            shutil.rmtree(staging)  # a copy stopped half way before the move was recorded
        staging.mkdir()
        for name in present:
            if (current / name).is_dir():
                shutil.copytree(current / name, staging / name)
            else:
                shutil.copy2(current / name, staging / name)
        document.update(store_root=str(wanted) if location else '', moved_from=str(current))
        write_document(path, document)
        _finish(current, wanted)
        document.pop('moved_from')
    else:
        document['store_root'] = str(wanted) if location else ''
    write_document(path, document)
    return ''


def write_document(path, document):
    from phemacast.network.configure import write
    write(path, document)


def pulser_config(path, document):
    """The site pulser's pulses, run in local mode with pools in the state folder."""
    site = json.loads(SITE_CONFIG.read_text())
    state = Path(path).parent
    store = store_root(path, document)  # the index and the files: the chosen location, else the state folder
    config = {'name': NAME, 'host': '127.0.0.1', 'port': document['local_network']['port'], 'plaza_url': '',
              'role': 'pulser', 'description': 'Files you keep on this computer.', 'tags': site['tags'],
              'pools': [{'type': 'FileSystemPool', 'name': 'local_asset_storage', 'root_path': str(state / 'agent')}],
              'asset_storage': {'mode': 'local', 'sweep_seconds': 3600, 'limits': document['limits'],
                                # The built-in tables, vectors and graph stores move with the files; the list of stores
                                # stays in the state folder.
                                'collections_root': str(store / 'collections'), 'stores_file': str(state / 'stores.json'),
                                'settings_place': 'manager',
                                'metadata_pool': {'type': 'SQLitePool', 'name': 'asset_metadata',
                                                  'db_path': str(store / 'assets.sqlite')},
                                'blob_pool': {'type': 'FileSystemPool', 'name': 'asset_blobs',
                                              'root_path': str(store / 'blobs')}},
              'supported_pulses': copy.deepcopy([p for p in site['supported_pulses'] if p['name'] in PULSES]),
              'local_network': {**document['local_network'], 'pulses': list(PULSES),
                                'permission_groups': copy.deepcopy(PERMISSION_GROUPS),
                                'admin_operations': list(ADMIN_OPERATIONS)}}
    return config


def build(path):
    """The pulser and its local resource, which also serves the Asset Storage view (its release captured in the state
    folder's view-releases) and ships its Phema."""
    from phemacast.asset_storage.release import local_publication
    from phemacast.network.pulser import install_pulser_local
    from phemacast.pulsers.asset_storage_pulser import AssetStoragePulser
    document = json.loads(Path(path).read_text())
    pulser = AssetStoragePulser(config=pulser_config(path, document), auto_register=False)
    views, phemas = local_publication(pulser, pulser.raw_config['local_network'], Path(path).parent / 'view-releases')
    resource = install_pulser_local(pulser, views=views, phemas=phemas)
    return pulser, resource


def network_mounts():
    """The folders where a network share is mounted (prompits.core.asset_stores.network_mounts)."""
    from prompits.core.asset_stores import network_mounts as mounts
    return mounts()


def drives():
    """Drives connected to this computer besides its own disk, to offer as the location
    (prompits.core.asset_stores.connected_drives)."""
    from prompits.core.asset_stores import connected_drives
    return connected_drives()


def health(pulser, path):
    """Ready unless the disk that holds the files is too full to keep anything new. Its details offer the drives
    connected now as the location (prompits.components.health `details`)."""
    from prompits.components.health import health_payload
    try:
        details = {'suggestions': {'location': drives()}}
    except OSError:
        details = {}
    if shutil.disk_usage(store_root(path, json.loads(Path(path).read_text()))).free < pulser.asset_store.limits.min_free_bytes:
        full = said('full')
        return health_payload(ready=False, version='', details=details, reason=full, reasons=reasons(full))
    return health_payload(ready=True, version='', details=details)


async def serve(path, health_port=None, retry_seconds=10):
    """Answer the health check at once; bring the files to their location first (saying so), then serve them. While
    the location is not available, it says so and looks again every `retry_seconds`."""
    from prompits.components.health import health_payload, serve_health
    status = {'reason': said('starting'), 'pulser': None}

    def report():
        return health(status['pulser'], path) if status['pulser'] else \
            health_payload(ready=False, version='', reason=status['reason'], reasons=reasons(status['reason']))
    checker = await serve_health(health_port, report) if health_port else None
    resource = None
    try:
        while problem := await asyncio.to_thread(settle_location, path, lambda words: status.update(reason=words)):
            status['reason'] = problem
            await asyncio.sleep(retry_seconds)
        pulser, resource = build(path)
        await resource.start()
        status['pulser'] = pulser
        await resource.task
    finally:
        if checker:
            checker.close()
        if resource:
            await resource.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
