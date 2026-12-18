"""The manager's immutable view release and its Phema.

The view runs in the Terminal's confined frame and reaches the manager only through the Phema's declared
composition reference. The manager serves the release as a local resource (`/local/v2/views/<release>/<file>`),
so its origin is the manager's own address on this computer (`http://127.0.0.1:<port>`).
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path

from prompits.core.capabilities import digest
from phemacast.agent_view import list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view.contracts import MANIFEST, CONFINED_CAPABILITY, ai_action_extensions, validate_manifest, verify_assets
from phemacast.core.composition_permissions import KEY as PERMISSIONS
from phemacast.core.layout import GRAMMAR, from_layout
from .contracts import ENVELOPE, NAME, VIEW_ID

ROOT = Path(__file__).resolve().parent
UI = ROOT / 'ui'
PREFIX = '/local/v2/views/'
FILES = {'script': 'manager.js', 'style': 'manager.css'}
REFERENCE = 'mas-manager'
CHECKOUT = ROOT.parents[1]
PHEMA_VERSION = 1
TITLE = 'Retis MAS Manager'
DESCRIPTION = 'Install, update, start, stop and watch Retis components on this computer.'
MESSAGES = {TITLE: 'Retis MAS 管理員', DESCRIPTION: '在這台電腦上安裝、更新、啟動、停止並監看 Retis 元件。', 'Host': '主機'}
PARAMETERS = {
    # The computer this window manages; "this computer" until the owner's other computers can be chosen.
    'host': {'type': 'string', 'title': 'Host', 'maxLength': 128, 'default': 'this-computer', 'readOnly': True},
}

# What an AI app may ask this view to do (phemacast:ai-actions). The view's own code runs each one with the steps a click
# takes (ui/manager.js aiActions): it reads the components' status, their logs and licences, and the Devices and Sharing
# lists with Sharing's Plaza section (read only); it runs Check for updates, which only reads the parts list's offers (nothing downloads or installs);
# and it changes only the component settings named in AI_SETTINGS, of a component that is not running, as the settings
# form's Save does. Installing, updating, starting,
# stopping, restarting, rolling back, removing, data downloads and problem reports act on this computer, and accepting a
# component's terms is the person's, so none is offered.
# ai-actions: none, for every other component setting: Local LLM's model servers (whether each is used, its address and
# the other servers) are connections, and its default model and embedding model may name a model served from elsewhere;
# of Local Chat's settings, which models people may use is an access decision for everyone this computer serves, keeping
# conversations or the log fewer days deletes them, whether questions and answers are logged decides what is recorded
# of everyone who asks (trust), and the office library's folder decides which files everyone may read (sharing).
# AssetStorage's location decides where the person's files go (they move there) and its limits are storage ceilings;
# keeping its audit trail fewer years deletes days of it, and whether the trail records listings decides what the
# owner's record of who did what covers (trust). Nor for Remove's
# Keep data box and the terms an install or update asks to accept. Nor for the Devices tab: sharing, approving or
# denying a device, revoking it and which components devices may use are trust and approval decisions; nor for
# Sharing's Plaza section: linking to a site and approving there, leaving it and Share on Plaza are trust and sharing
# decisions, and the computer's name is what sites and devices show of this computer; nor for the bar's MAS Manager
# name, which is what this computer's Terminals show of this MAS Manager and its components; nor for Sharing's Agents on
# Plaza: letting a Plaza agent use a component (B1) is a trust decision; nor for a key setting (a secret),
# which only the person types; nor for the settings form's folder browser, where only the owner chooses a folder on
# this computer, and its Show hidden folders box.
# Local Chat's limits joined Local Analyst's name on 2026-12-09 (Alvin: "mcp should be provided before release", MCP
# gap 9): how many answers a server writes at a time, the longest answer and wait, and the recent messages sent along.
AI_SETTINGS = {'local-analyst': ('name',),
               'local-llm': ('answers_per_server', 'longest_answer', 'longest_wait', 'context_chars')}
# The settings in AI_SETTINGS, by field id, as the components declare them (scripts/build_components.py).
SETTING_VALUES = {
    'name': {'type': 'string', 'maxLength': 60, 'pattern': '^[^\\u0000-\\u001f\\u007f]*$',
             'description': "Local Analyst's name as this computer's Terminal lists it; empty: Local Analyst."},
    'answers_per_server': {'type': 'integer', 'minimum': 1, 'maximum': 8,
                           'description': "Local LLM: answers Local Chat has a model server write at a time; others wait in line."},
    'longest_answer': {'type': 'integer', 'minimum': 10, 'maximum': 3600,
                       'description': 'Local LLM: seconds after which an answer still being written stops.'},
    'longest_wait': {'type': 'integer', 'minimum': 10, 'maximum': 3600,
                     'description': 'Local LLM: seconds after which a question still waiting in line gives up.'},
    'context_chars': {'type': 'integer', 'minimum': 1000, 'maximum': 400000,
                      'description': "Local LLM: characters of recent messages sent with a question, within the model's context."},
}
COMPONENT = {'type': 'string', 'minLength': 1, 'maxLength': 80,
             'description': 'A component as its row names it (e.g. Local Analyst), or its id (e.g. local-analyst).'}


def ai_action(identity, title, description, effect, properties, required=()):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': properties,
                            **({'required': list(required)} if required else {})},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': 'auto', 'sourceModes': ['parameters']}


VIEW_ACTIONS = {'version': '1.0.0', 'actions': [
    ai_action('describe', 'Describe the components',
              'Reads the manager\'s status again, as Refresh does, and says this MAS Manager\'s name and version, then '
              'lists each Retis component on this computer: its '
              'version, state, an update waiting, its last error, a data download, its CPU, memory and disk use, and the '
              'settings an AI app may change; then the alerts and recent events. Nothing changes.', 'read', {}),
    ai_action('set_settings', 'Change a component setting',
              'Changes a stopped component\'s settings as its Settings form\'s Save does: Local Analyst\'s name, and '
              'Local LLM\'s Local Chat limits (answers at a time per server, the longest answer and the longest wait in '
              'seconds, the characters of recent messages sent with a question). Refused while the component runs, since saving restarts it (stop it in the window first), and while '
              'its settings are open in the window. Answers with the values before and after.', 'edit',
              {'component': COMPONENT, 'values': {'type': 'object', 'additionalProperties': False, 'minProperties': 1,
                                                  'properties': deepcopy(SETTING_VALUES),
                                                  'description': 'The settings to change, by name.'}},
              ['component', 'values']),
    ai_action('check_updates', 'Check for updates',
              'Runs Check for updates: the manager reads its parts list again, which says which component versions are '
              'offered (nothing downloads or installs), then answers the updates waiting. Installing them stays in the '
              'window. Refused where the page shows no such button.', 'run', {}),
    ai_action('read_logs', 'Read a component\'s log',
              'The newest lines of a component\'s log, oldest first, as Logs shows them, and its data download\'s; skip '
              'pages back to older lines. Nothing changes.', 'read',
              {'component': deepcopy(COMPONENT),
               'lines': {'type': 'integer', 'minimum': 1, 'maximum': 200, 'description': 'How many lines; 50 when left out.'},
               'skip': {'type': 'integer', 'minimum': 0, 'maximum': 800,
                        'description': 'Newest lines to skip; an answer gives next_skip while older lines are left.'}},
              ['component']),
    ai_action('read_licences', 'Read a component\'s licences',
              'The open-source libraries a component uses with their licences, then a part of their licence texts as '
              'Licences shows them (at most 20,000 characters); offset reads the next part. Nothing changes.', 'read',
              {'component': deepcopy(COMPONENT),
               'offset': {'type': 'integer', 'minimum': 0, 'maximum': 100_000_000,
                          'description': 'Where the part starts; an answer gives next_offset while more is left.'}},
              ['component']),
    ai_action('read_devices', 'Read the devices and sharing',
              'What the Devices and Sharing tabs list: whether devices may ask to pair, the requests waiting, the paired '
              'devices (role, when paired and last seen, how they came, model and system if told), each component '
              'shared with what each role may do, and Sharing\'s Plaza section: this computer\'s name, each Plaza and '
              'its state, and the components on Plaza. Read only: deciding about a device or what is shared, and '
              'linking, approving or leaving a site, stay in the window.', 'read', {}),
    # The Components list (phemacast's list-detail kit): find components by words and sort them, or open one, as the
    # list's filter, sort and a click do. They change only what the page shows.
    *list_detail.ai_actions('components', 'components', sorts=('name', 'state', 'version')),
]}
# Each AI action's title in the Terminal's other languages, so the Allow card and the "changed" note read in the person's
# own: worded as this page words its buttons and tabs (ui/manager.js MESSAGES: 元件, 檢查更新, 記錄, 授權條款, 裝置, 分享)
# and as the Terminal does (ui-messages.tsv). contracts.ai_action_extensions refuses a title missing a language.
AI_TITLES = {
    'Describe the components': {'zh-Hant': '說明各元件', 'zh-Hans': '说明各组件', 'ja': 'コンポーネントを説明',
                                'es': 'Describir los componentes', 'fr': 'Décrire les composants'},
    'Change a component setting': {'zh-Hant': '變更元件設定', 'zh-Hans': '变更组件设置', 'ja': 'コンポーネントの設定を変更',
                                   'es': 'Cambiar la configuración de un componente', 'fr': 'Modifier un paramètre d’un composant'},
    'Check for updates': {'zh-Hant': '檢查更新', 'zh-Hans': '检查更新', 'ja': '更新を確認', 'es': 'Buscar actualizaciones',
                          'fr': 'Rechercher des mises à jour'},
    "Read a component's log": {'zh-Hant': '讀取元件記錄', 'zh-Hans': '读取组件日志', 'ja': 'コンポーネントのログを読み取る',
                               'es': 'Leer el registro de un componente', 'fr': 'Lire le journal d’un composant'},
    "Read a component's licences": {'zh-Hant': '讀取元件授權條款', 'zh-Hans': '读取组件许可条款',
                                    'ja': 'コンポーネントのライセンスを読み取る', 'es': 'Leer las licencias de un componente',
                                    'fr': 'Lire les licences d’un composant'},
    'Read the devices and sharing': {'zh-Hant': '讀取裝置與分享', 'zh-Hans': '读取设备与共享', 'ja': 'デバイスと共有を読み取る',
                                     'es': 'Leer los dispositivos y el uso compartido', 'fr': 'Lire les appareils et le partage'},
    # The Components list's two (list_detail.ai_actions): its filter box reads 篩選元件.
    'Find components': {'zh-Hant': '尋找元件', 'zh-Hans': '查找组件', 'ja': 'コンポーネントを探す', 'es': 'Buscar componentes',
                        'fr': 'Rechercher des composants'},
    'Open one of the components': {'zh-Hant': '開啟其中一個元件', 'zh-Hans': '打开其中一个组件', 'ja': 'コンポーネントを1つ開く',
                                   'es': 'Abrir uno de los componentes', 'fr': 'Ouvrir l’un des composants'},
}


def view_files():
    # The list-detail kit is part of the page, so a change to it is a new release too.
    return [*sorted(p for p in UI.iterdir() if p.is_file() and p.suffix in ('.js', '.css')), list_detail.SCRIPT, list_detail.STYLE,
            ROOT / 'release.py', ROOT / 'contracts.py']


def bindings():
    return [{'id': REFERENCE, 'schemaDigest': digest(ENVELOPE)}]


def assets():
    """The page's script and style: phemacast's list-detail kit first (the page's lists use it, AGENTS.md "Lists are list and
    detail"), then the page's own, which may restyle the kit."""
    return {'script': list_detail_script.plain_script().encode() + (UI / FILES['script']).read_bytes(),
            'style': list_detail.STYLE.read_bytes() + b'\n' + (UI / FILES['style']).read_bytes()}


def capture(publisher_id, origin, destination):
    """Write one immutable release outside the checkout; return (directory, manifest).

    `publisher_id` is the id the Terminal lists this local resource under, `origin` its address on this computer.
    """
    destination = Path(destination).expanduser().resolve()
    if destination.is_relative_to(CHECKOUT):
        raise ValueError('Keep view releases outside the source checkout.')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in view_files()}
    build = digest(hashes)
    files = assets()
    origin = str(origin).rstrip('/')
    # The actions the release offers are part of its identity: a new list is a new release, never a collision.
    release = digest({'build': build, 'publisher': publisher_id, 'origin': origin, 'bindings': bindings(),
                      'assets': {kind: hashlib.sha256(data).hexdigest() for kind, data in files.items()},
                      'aiActions': VIEW_ACTIONS})
    manifest = validate_manifest({
        'schema': MANIFEST, 'version': '1.0.0', 'publisher': {'agentId': publisher_id, 'implementationDigest': build},
        'viewId': VIEW_ID, 'release': release, 'origin': origin,
        'assets': {kind: {'path': PREFIX + release + '/' + FILES[kind], 'digest': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
                   for kind, data in files.items()},
        'html': '<main id="mas-manager"></main>',
        'parameterSchema': {'type': 'object', 'additionalProperties': False,
                            'properties': {'phema_version': {'type': 'integer', 'minimum': 1, 'maximum': 1000}}},
        'operations': [], 'dependencies': [],
        'requirements': [{'id': CONFINED_CAPABILITY['id'], 'version': CONFINED_CAPABILITY['version']}],
        'disclosure': {'codeExecution': True, 'privateData': False, 'localNetwork': True, 'confidentialRequiresEgressGuard': True},
        'extensions': {'phemacast:composition-references': {'version': '1.0.0', 'bindings': bindings()},
                       **ai_action_extensions(VIEW_ACTIONS['actions'], AI_TITLES),
                       'attas:mas-manager': {'catalogOwner': 'App Consultant', 'executionOwner': TITLE, 'sourceHashes': hashes}}},
        allow_local=True)
    verify_assets(manifest, files)
    directory = destination / release
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    written = {FILES['script']: files['script'], FILES['style']: files['style'],
               'manifest.json': json.dumps(manifest, sort_keys=True, indent=2).encode()}
    for name, data in written.items():
        target = directory / name
        if target.exists():
            if target.read_bytes() != data:
                raise ValueError('Immutable view release collision.')
            continue
        with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o400), 'wb') as stream:
            stream.write(data)
    return directory, manifest


def advertise(agent, directory, manifest):
    """Put the release in the agent card's view catalog; return the views map the local resource serves."""
    catalog = agent.agent_card.setdefault('meta', {}).setdefault('phemacast_agent_views', {'schema': 'phemacast:agent-view-catalog/1', 'views': []})
    row = {'viewId': VIEW_ID, 'release': manifest['release'], 'manifestDigest': digest(manifest),
           'manifestPath': PREFIX + manifest['release'] + '/manifest.json'}
    catalog['views'] = [view for view in catalog.get('views', []) if view.get('viewId') != VIEW_ID] + [row]
    return {manifest['release']: Path(directory)}


def phema(agent_id, owner='', extensions=None):
    """The manager Phema. It follows the manager's current view release."""
    refs = [{'id': REFERENCE, 'kind': 'pulse', 'target': {'agentId': agent_id, 'pulse': NAME}, 'inputs': {},
             'interaction': {'inputSchema': deepcopy(ENVELOPE)}, 'refresh': {'trigger': 'manual'}, 'maxAgeSeconds': 0,
             'timeoutSeconds': 120, 'onFailure': 'unavailable'}]
    media = {'agentId': agent_id, 'viewId': VIEW_ID, 'release': 'current', 'manifestDigest': 'current', 'sourceMode': 'parameters',
             'parameters': {'phema_version': PHEMA_VERSION},
             'extensions': {'phemacast:composition-references': {'version': '1.0.0', 'bindings': bindings()}}}
    ui = {'version': 1, 'defaultLocale': 'en', 'messages': {key: {'zh-Hant': value} for key, value in MESSAGES.items()}}
    document = {'id': VIEW_ID, 'name': TITLE, 'description': DESCRIPTION, 'extensions': {'phemacast:ui': ui},
                'design': {'schemaVersion': GRAMMAR, 'id': VIEW_ID, 'title': TITLE, 'params': deepcopy(PARAMETERS), 'dataRequirements': [],
                           'layout': {'id': 'mas-manager-layout', 'type': 'grid', 'columns': 12, 'children': [{
                               'id': 'manager', 'title': TITLE, 'renderer': {'id': CONFINED_CAPABILITY['id'], 'version': '1.0.0'},
                               'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 6}, 'media': media}]}}}
    # Every call is free and acts only on this computer's components.
    permissions = {'version': '1', 'references': [{'id': REFERENCE, 'effect': 'action', 'classification': 'private', 'maxPoints': 0}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [], 'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': PERMISSIONS, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', PERMISSIONS: permissions, **deepcopy(extensions or {})})
