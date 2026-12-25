"""Local RSS's RSS Viewer: its portable Phema and its two immutable view releases, using existing host capabilities.

The Phema (revision 5) names the reader (`rss-reader`, view/reader.js): articles and subscriptions Local RSS keeps,
read and changed through its one `rss_local` reference. Copies of the Phema from before revision 5 name the earlier
viewer (`rss-viewer`, view/viewer.js), which keeps its feeds as page values; Local RSS still serves it, so those copies
keep working until their user takes the update. A Terminal's agent-view channel lets a view call only the agent that
published it (phemacast/agent_view/candidate/composition-channel.mjs); other RSS sources are reached through Local RSS's
data requests."""
import json
from copy import deepcopy
from pathlib import Path
from prompits.core.capabilities import digest
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view import ai_consent as consent_kit, list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view import saved_work
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY
from phemacast.core.layout import GRAMMAR, from_layout
from .contracts import (AGENT_ID, GROUP_ENTRY, GROUP_ID, GROUP_NAME, INPUT, LANGUAGES, LOCAL_ENVELOPE, LOCAL_PULSE,
                        LOCAL_REFERENCE, PULSE, READER_VIEW_ID, REFERENCE, VIEW_ID, VIEWER_FEED, record)
from .defaults import FEEDS as DEFAULT_FEEDS, GROUP_OF

PACKAGE = Path(__file__).resolve().parent
# The panel renderer a Terminal installs for agent views (1.0.0). The release's own manifest asks the confined runtime
# for CONFINED_CAPABILITY (1.1.0); asking the panel for 1.1.0 left the reader "Renderer unavailable" in 28410.
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
# A Terminal keeps its own copy of a Phema a component ships and takes a new one only when the advertised revision
# goes up (attas/data_terminal_phemar/phema_library.py). Raise it with every change to the Phema; a test pins the
# digest of each revision. 2: the reader reads its own source, with no source picker, and asks for renderer 1.0.0.
# 3: it starts with the source's default feeds (defaults.py) and keeps up to MAX_FEEDS of them.
# 4: feeds in groups, up to 100; a `groups` page value names the groups taken from a feed group directory; other panels
# may change `feeds` and `groups` (the site's RSS Feed Groups panel adds groups) but only read `source_agent`.
# 5: Local RSS keeps the subscriptions (AGENTS.md: a local service may keep its user's data, Alvin 2026-11-24): the
# reader view, one `rss_local` reference, `source_agent` as the RSS source picked, and `follow` for groups another
# panel asks it to follow. `feeds` and `groups` stay, read once, so an earlier copy's list moves into Local RSS.
# 6: translating a story with a Plaza model costs points: the `rss_local` reference may spend up to TRANSLATE_POINTS
# on one call (one part of a story), which the viewer allows in the Phema's permission review (♧). Every other call is free.
# 7: its name and description in Traditional Chinese (DOCUMENT_UI), so the Terminal's Phema chooser shows them.
# 8: its settings' titles in Traditional Chinese.
# 9: TRANSLATE_POINTS is 40: a model on the site charges by tokens, up to about 10 points a part on Claude Sonnet.
PHEMA_REVISION = 9
NAME = 'RSS Viewer'
DESCRIPTION = 'Read the RSS and Atom feeds you subscribe to in Local RSS; browse and follow feed groups.'
# The Phema's own name and description in the viewer's language (the chooser and the window title read them).
DOCUMENT_UI = {'version': 1, 'defaultLocale': 'en', 'messages': {
    NAME: {'zh-Hant': 'RSS 閱讀器'},
    DESCRIPTION: {'zh-Hant': '閱讀您在 Local RSS 訂閱的 RSS 與 Atom 新聞來源；瀏覽並追蹤訂閱群組。'},
    'RSS source': {'zh-Hant': 'RSS 來源'}, 'Groups to follow': {'zh-Hant': '要追蹤的群組'},
    'Feeds (before revision 5)': {'zh-Hant': '新聞來源（版本 5 以前）'}, 'Groups (before revision 5)': {'zh-Hant': '群組（版本 5 以前）'}}}
TRANSLATE_POINTS = 40
MAX_FEEDS = 100  # the viewer reads them INPUT's 20 at a time; 100 feeds stay well under a panel value's 32 KB
MAX_GROUPS = 40
PLACEHOLDER = '/*rss-defaults*/[]'


# Where a local resource serves its view's files (phemacast/network/service.py): a Terminal reads a local publisher's
# manifest and assets only under this path (phemacast/agent_view/transport.py LocalPublisherTransport).
PREFIX = '/local/v2/views/'
# A group another panel asks this viewer to follow (the site's RSS Feed Groups panel): a directory group id and the RSS
# source whose directory lists it. The viewer has Local RSS follow it and clears the list.
FOLLOW = record({'id': GROUP_ID, 'source': AGENT_ID, 'name': GROUP_NAME}, ['id'])
PARAMETERS = {
    'source_agent': {'type': 'string', 'title': 'RSS source', 'maxLength': 200, 'readOnly': True},
    'follow': {'type': 'array', 'title': 'Groups to follow', 'maxItems': MAX_GROUPS, 'items': deepcopy(FOLLOW), 'default': [],
               'readOnly': True},
    # An earlier copy's feed list and directory groups, moved into Local RSS the first time the reader opens.
    'feeds': {'type': 'array', 'title': 'Feeds (before revision 5)', 'maxItems': MAX_FEEDS, 'items': deepcopy(VIEWER_FEED),
              'default': [], 'readOnly': True},
    'groups': {'type': 'array', 'title': 'Groups (before revision 5)', 'maxItems': MAX_GROUPS, 'items': deepcopy(GROUP_ENTRY),
               'default': [], 'readOnly': True},
}
# What other open panels may do with this viewer's page values once the user allows it (♧): ask it to follow groups,
# never point it at another source or change its feeds.
PORTS = {'share': {'source_agent': 'read', 'follow': 'readWrite', 'feeds': 'read', 'groups': 'read'}}


def script() -> str:
    """opml.js, then viewer.js with the default feeds written in, so a viewer that has none can start with them."""
    text = (PACKAGE / 'view/viewer.js').read_text(encoding='utf-8')
    assert text.count(PLACEHOLDER) == 1, 'viewer.js must name the default feeds once'
    listed = json.dumps([{'url': f['url'], 'name': f['name'], 'group': GROUP_OF[f['id']]} for f in DEFAULT_FEEDS],
                        ensure_ascii=False, separators=(',', ':'))
    return (PACKAGE / 'view/opml.js').read_text(encoding='utf-8') + '\n' + text.replace(PLACEHOLDER, listed)


# What an AI app may ask these views to do (manifest extension phemacast:ai-actions). Each view's own code runs every
# action with the steps a click takes (the `actions` reader.js, viewer.js and groups.js register), so Local RSS (or, for
# a viewer from before revision 5, the Terminal's page values) keeps the subscriptions as it always does. Subscribing
# and following, turning feeds and groups on or off, their frequencies and names change only the user's own
# subscriptions: they are edits. Translate (the reader only; the viewer from before revision 5 has none) is a paid run
# with a Plaza model alone, at most TRANSLATE_POINTS an action within the AI app's daily points (Alvin, "Yes, fix them
# first", 2026-11-29). Never declared: translating with the user's own key or a model on this computer (keys are never
# offered to AI apps; those stay in the window), Remove, Remove group and Unfollow (deletes), Import OPML from a file
# (the text is enough), Open article (`show` answers with the story's address), and a note left empty (it removes the
# note). Items are named as people name them: a feed by its name or address, a group or a story by its name or title,
# an RSS source, an AssetStorage, a Plaza model or a saved snapshot by the name the window shows.
def ai_action(identity, title, description, effect, properties, required=(), points=0, modes=('parameters',), **schema):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {}), **schema},
            'outputSchema': {'type': 'object'}, 'maxPoints': points, 'confirm': 'auto', 'sourceModes': list(modes)}


FREQUENCY = {'enum': [0, 60, 300, 900, 1800, 3600, 21600, 86400], 'description': 'Seconds between reads; 0 reads it only on Refresh.'}
FEED_URL = {'type': 'string', 'minLength': 8, 'maxLength': 2048, 'pattern': '^[Hh][Tt][Tt][Pp][Ss]?://',
            'description': "The feed's public http or https address."}
FEED_REF = {'type': 'string', 'minLength': 1, 'maxLength': 2048, 'description': 'A feed, by its name or address.'}
GROUP_REF = {'type': 'string', 'minLength': 1, 'maxLength': 80, 'description': 'A group, by its name.'}
NEW_NAME = {'type': 'string', 'minLength': 1, 'maxLength': 60, 'pattern': '\\S', 'description': 'The new name.'}
TITLE = {'type': 'string', 'minLength': 1, 'maxLength': 500, 'description': 'A story, by its title as describe lists it.'}
OPML = {'type': 'string', 'minLength': 1, 'maxLength': 200000, 'description': 'OPML text, as another reader exports it.'}
NEW_FEED = {'url': FEED_URL, 'name': {'type': 'string', 'maxLength': 100}, 'group': {'type': 'string', 'maxLength': 60},
            'frequency_seconds': FREQUENCY}
SHOW = {'filter': {'type': 'string', 'maxLength': 2048, 'description': 'A group or feed to list, by its name; empty for all feeds.'},
        'search': {'type': 'string', 'maxLength': 200}, 'article': TITLE}
DESCRIBE = ('Lists the subscriptions by group (each feed\'s name, address, whether it is on and how often it is read), the '
            'stories the list shows (titles, feeds, times, tags) and the story open. Nothing changes.')
# The saved snapshots a view in snapshot mode lists in its Snapshot menu, by the name the menu shows.
SNAPSHOT = {'type': 'string', 'minLength': 1, 'maxLength': 200,
            'description': 'A saved snapshot, by its name or the time it was saved, as describe lists it.'}
VIEW_SNAPSHOT = ('Picks a saved snapshot in the Snapshot menu and shows its content, as View Content does, and answers with '
                 'the stories it holds. Only in snapshot mode; nothing is read from the feeds.')
DATES = {'enum': ['', 'today', '24h', '3d', '7d', '30d'],
         'description': 'How recent the stories are, as the Date menu says: empty for any time, today, or the last 24 hours, 3, 7 or 30 days.'}
LANGUAGE = {'enum': ['', *LANGUAGES], 'description': 'A language code, as browse lists them, or empty for all.'}
PAGE = {'type': 'integer', 'minimum': 1, 'maximum': 100, 'description': 'Which page of the answer, 20 groups to a page.'}
READER_ACTIONS = (
    ai_action('describe', 'Describe the RSS Viewer', DESCRIBE + ' Also the RSS sources there are and the one picked, the '
              'AssetStorages notes may go to, the Plaza models translate may use (with their points), the tab shown, the '
              'date filter, the sort and the text sizes; in snapshot mode, the saved snapshots.', 'read', {},
              modes=('parameters', 'snapshot')),
    ai_action('show', 'Show stories or subscriptions',
              'Shows the Articles, Subscriptions or Browse groups tab, lists one group or feed, searches, filters by date or '
              'sorts the list, opens a story or shows its original or the translation kept for it, and searches or chooses '
              'a group of your subscriptions, as clicking them does. Opening a story answers with its title, feed, time, '
              'address, tags and the start of its text; the Browse groups tab answers with the directory\'s first page.',
              'view', {'tab': {'enum': ['articles', 'subscriptions', 'browse']}, **SHOW, 'when': DATES,
                       'sort': {'enum': ['date', 'title', 'feed'], 'description': 'What the list is sorted by.'},
                       'descending': {'type': 'boolean', 'description': 'Newest, or Z to A, first; a date sort starts newest first.'},
                       'original': {'type': 'boolean', 'description': 'True shows the story\'s original text, false the translation '
                                    'this window keeps for it (as Show original and Show translation do); translate makes one.'},
                       'group_search': {'type': 'string', 'maxLength': 80, 'description': 'Searches your groups, as their filter box does.'},
                       'group': {**GROUP_REF, 'description': 'One of your groups to open beside the list, by its name.'}},
              minProperties=1),
    ai_action('browse', 'Browse the feed group directory',
              'Shows the Browse groups tab of the RSS source picked, by language and topic, searches it or opens one group, '
              'as its menus, filter box and list do, and answers with the directory a page at a time: the languages and '
              'topics, and each group\'s name, language, topics, number of feeds and whether you follow it. An opened group '
              'answers with its description and feeds. follow_group follows one.', 'view',
              {'language': LANGUAGE, 'topic': {'type': 'string', 'maxLength': 40, 'description': 'A topic, by its name or code as '
                                               'browse lists them, or empty for all.'},
               'search': {'type': 'string', 'maxLength': 80}, 'group': {**GROUP_REF, 'description': 'A directory group to open, by its name.'},
               'page': PAGE}),
    ai_action('add_feed', 'Subscribe to a feed',
              'Subscribes to a feed by its address, as Add feed does, in a group of your own (new or existing) or none, '
              'and reads it at once.', 'edit', NEW_FEED, ['url']),
    ai_action('follow_group', 'Follow a feed group',
              'Follows a group from the feed group directory of the RSS source picked (or the one named), as Follow does: '
              'Local RSS keeps it in sync with the directory. Answers with the group\'s feeds.', 'edit',
              {'group': {**GROUP_REF, 'description': "A directory group, by its name (in any of its languages)."},
               'source': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'description': 'An RSS source, by its name.'}}, ['group']),
    ai_action('set_group', 'Change a group',
              'Turns a group of your subscriptions on or off, sets its default frequency or renames it, as its controls do. '
              'Only what is named changes.', 'edit',
              {'group': GROUP_REF, 'on': {'type': 'boolean'}, 'frequency_seconds': FREQUENCY, 'name': NEW_NAME}, ['group'], minProperties=2),
    ai_action('set_feed', 'Change a feed',
              'Turns a subscribed feed on or off or sets its own frequency (null for its group\'s default), as its controls '
              'do.', 'edit', {'feed': FEED_REF, 'on': {'type': 'boolean'},
                              'frequency_seconds': {**FREQUENCY, 'enum': [None, *FREQUENCY['enum']],
                                                    'description': "Seconds between reads, or null for the group's default."}},
              ['feed'], minProperties=2),
    ai_action('import_opml', 'Import OPML', 'Subscribes to the feeds in OPML text, as Import OPML does; feeds already listed '
              'are skipped.', 'edit', {'opml': OPML}, ['opml']),
    ai_action('choose_source', 'Choose the RSS source',
              'Picks the RSS source groups are browsed and feeds refreshed through, as the RSS source menu does.', 'edit',
              {'source': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'description': 'An RSS source, by its name.'}}, ['source']),
    ai_action('refresh', 'Refresh', 'Reads the subscribed feeds now through the RSS source picked, as Refresh does. Free.',
              'run', {}),
    ai_action('save_note', 'Keep a note on a story',
              'Keeps your note on a story in the AssetStorage picked for notes (or the one named), as Save note does. It '
              'replaces the note kept on that story; refused while a note on it is being typed in the window.', 'edit',
              {'article': TITLE, 'text': {'type': 'string', 'minLength': 1, 'maxLength': 20000, 'pattern': '\\S'},
               'store': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'description': 'An AssetStorage, by its name.'}},
              ['article', 'text']),
    ai_action('read_note', 'Read the note on a story',
              'Reads your note on a story from the AssetStorage picked for notes (or the one named), as the note pane shows '
              'it, with when it was saved. Nothing changes.', 'read',
              {'article': TITLE, 'store': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'description': 'An AssetStorage, by its name.'}},
              ['article']),
    # A Plaza model only: the user's own key and models on this computer stay in the window (keys are never offered).
    ai_action('translate', 'Translate a story',
              'Translates the story open (or the one named) with a Plaza model, as the Model and Translate to menus and '
              'Translate do, and the window shows it. Each part of a story costs what the model used; one action spends '
              f'at most {TRANSLATE_POINTS}, so a long story may need translate again to go on, and parts already translated '
              'cost nothing. Answers with the translated title and text, the parts done and the points they cost. '
              'Refused until the person agrees in the window to send stories to its AI provider.',
              'run', {'article': TITLE,
                      'language': {'enum': list(LANGUAGES), 'description': 'The language to translate into, as the Translate '
                                   'to menu offers it; without it, the one the menu shows.'},
                      'model': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'A Plaza model, by its name '
                                'as describe lists it; without it, the one picked if it is a Plaza model, else the first.'}},
              points=TRANSLATE_POINTS),
    ai_action('set_text_size', 'Set a text size',
              'Sets the text size of the list, the story or the note pane, as its A− and A+ do (1 is the usual size).', 'view',
              {'pane': {'enum': ['list', 'story', 'note']}, 'size': {'enum': [0.85, 1, 1.15, 1.3, 1.5, 1.75]}}, ['pane', 'size']),
    ai_action('view_snapshot', 'View a saved snapshot', VIEW_SNAPSHOT, 'read', {'snapshot': SNAPSHOT}, ['snapshot'], modes=('snapshot',)),
)
# The RSS Viewer from before revision 5, which keeps its feeds as page values.
VIEWER_ACTIONS = (
    ai_action('describe', 'Describe the RSS Viewer', DESCRIBE + ' In snapshot mode, also the saved snapshots.', 'read', {},
              modes=('parameters', 'snapshot')),
    ai_action('show', 'Show stories', 'Lists one group or feed, searches the list, or opens a story, as clicking them does.',
              'view', SHOW, minProperties=1),
    ai_action('add_feed', 'Subscribe to a feed', 'Adds a feed by its address, as Add feed does, in a group or none.', 'edit',
              NEW_FEED, ['url']),
    ai_action('set_feed', 'Change a feed', "Turns a feed on or off, sets its frequency, or changes its address, name or group, "
              'as its controls and Edit do. Only what is named changes.', 'edit',
              {'feed': FEED_REF, 'on': {'type': 'boolean'}, 'frequency_seconds': FREQUENCY,
               'url': {**FEED_URL, 'description': "The feed's new public http or https address, as Edit changes it."},
               'name': {'type': 'string', 'maxLength': 100}, 'group': {'type': 'string', 'maxLength': 60}}, ['feed'], minProperties=2),
    ai_action('set_group', 'Change a group', "Turns a group's feeds on or off or renames it, as its controls do.", 'edit',
              {'group': GROUP_REF, 'on': {'type': 'boolean'}, 'name': NEW_NAME}, ['group'], minProperties=2),
    ai_action('import_opml', 'Import OPML', 'Adds the feeds in OPML text, as Import OPML does; feeds already listed are '
              'skipped.', 'edit', {'opml': OPML}, ['opml']),
    ai_action('refresh', 'Refresh', 'Reads every feed that is on now, as Refresh does. Free.', 'run', {}),
    ai_action('view_snapshot', 'View a saved snapshot', VIEW_SNAPSHOT, 'read', {'snapshot': SNAPSHOT}, ['snapshot'], modes=('snapshot',)),
)
# Each AI action's title (the reader's and the older viewer's) in the Terminal's other languages
# (contracts.AI_TITLE_LANGUAGES), in the words the windows use (view/reader.js and viewer.js ZH: 訂閱, 群組, 文章, 筆記,
# 更新, 快照, 匯入 OPML, RSS 閱讀器), so the Allow card and the "changed" note read as the window does.
AI_TITLES = {
    'Describe the RSS Viewer': {'zh-Hant': '說明 RSS 閱讀器', 'zh-Hans': '说明 RSS 阅读器', 'ja': 'RSS リーダーを説明',
                                'es': 'Describir el lector RSS', 'fr': 'Décrire le lecteur RSS'},
    'Show stories or subscriptions': {'zh-Hant': '顯示文章或訂閱', 'zh-Hans': '显示文章或订阅', 'ja': '記事または購読を表示',
                                      'es': 'Mostrar artículos o suscripciones',
                                      'fr': 'Afficher les articles ou les abonnements'},
    'Show stories': {'zh-Hant': '顯示文章', 'zh-Hans': '显示文章', 'ja': '記事を表示', 'es': 'Mostrar artículos',
                     'fr': 'Afficher les articles'},
    'Browse the feed group directory': {'zh-Hant': '瀏覽訂閱群組目錄', 'zh-Hans': '浏览订阅群组目录',
                                        'ja': 'フィードグループのディレクトリを閲覧',
                                        'es': 'Explorar el directorio de grupos de feeds',
                                        'fr': 'Parcourir l’annuaire des groupes de flux'},
    'Subscribe to a feed': {'zh-Hant': '新增訂閱', 'zh-Hans': '添加订阅', 'ja': 'フィードを購読',
                            'es': 'Suscribirse a un feed', 'fr': 'S’abonner à un flux'},
    'Follow a feed group': {'zh-Hant': '追蹤訂閱群組', 'zh-Hans': '追踪订阅群组', 'ja': 'フィードグループをフォロー',
                            'es': 'Seguir un grupo de feeds', 'fr': 'Suivre un groupe de flux'},
    'Change a group': {'zh-Hant': '變更群組', 'zh-Hans': '更改群组', 'ja': 'グループを変更',
                       'es': 'Cambiar un grupo', 'fr': 'Modifier un groupe'},
    'Change a feed': {'zh-Hant': '變更訂閱', 'zh-Hans': '更改订阅', 'ja': 'フィードを変更',
                      'es': 'Cambiar un feed', 'fr': 'Modifier un flux'},
    'Import OPML': {'zh-Hant': '匯入 OPML', 'zh-Hans': '导入 OPML', 'ja': 'OPML をインポート',
                    'es': 'Importar OPML', 'fr': 'Importer un OPML'},
    'Choose the RSS source': {'zh-Hant': '選擇 RSS 來源', 'zh-Hans': '选择 RSS 来源', 'ja': 'RSS ソースを選択',
                              'es': 'Elegir la fuente RSS', 'fr': 'Choisir la source RSS'},
    'Refresh': {'zh-Hant': '更新', 'zh-Hans': '更新', 'ja': '更新', 'es': 'Actualizar', 'fr': 'Actualiser'},
    'Keep a note on a story': {'zh-Hant': '儲存文章筆記', 'zh-Hans': '保存文章笔记', 'ja': '記事のメモを保存',
                               'es': 'Guardar una nota de un artículo', 'fr': 'Enregistrer une note sur un article'},
    'Read the note on a story': {'zh-Hant': '讀取文章筆記', 'zh-Hans': '读取文章笔记', 'ja': '記事のメモを読む',
                                 'es': 'Leer la nota de un artículo', 'fr': 'Lire la note d’un article'},
    'Translate a story': {'zh-Hant': '翻譯文章', 'zh-Hans': '翻译文章', 'ja': '記事を翻訳',
                          'es': 'Traducir un artículo', 'fr': 'Traduire un article'},
    'Set a text size': {'zh-Hant': '設定文字大小', 'zh-Hans': '设置文字大小', 'ja': '文字サイズを設定',
                        'es': 'Ajustar el tamaño del texto', 'fr': 'Régler la taille du texte'},
    'View a saved snapshot': {'zh-Hant': '檢視已儲存的快照', 'zh-Hans': '查看已保存的快照',
                              'ja': '保存済みのスナップショットを表示', 'es': 'Ver una instantánea guardada',
                              'fr': 'Voir un instantané enregistré'},
}


class RSSViewRelease(ViewRelease):
    def build(self, dependencies, directory):
        entry = Path(self.sources) / self.entry
        return script().encode('utf-8'), [PACKAGE / 'view/opml.js', entry, PACKAGE / 'defaults.py']


VIEW = RSSViewRelease(view_id=VIEW_ID, sources=PACKAGE / 'view', entry='viewer.js',
    styles=(str(PACKAGE / 'view/viewer.css'),), prefix=PREFIX, html='<main id="rss-viewer"></main>',
    owner='RSSDataSource', bindings=({'id': REFERENCE, 'schemaDigest': digest(INPUT)},),
    implementation=(str(PACKAGE / 'release.py'), str(PACKAGE / 'contracts.py'), str(PACKAGE / 'defaults.py'),
                    str(PACKAGE / 'view/opml.js')), ai_actions=VIEWER_ACTIONS, ai_titles=AI_TITLES)


class ReaderRelease(ViewRelease):
    """phemacast's list-detail kit, its consent question, its saved-work kit, opml.js and reader.js in one script, without a bundler: the
    reader's lists are lists beside the chosen item (AGENTS.md "Lists are list and detail"), and it asks before a story
    goes to an outside AI provider (phemacast/core/ai_consent.py)."""

    def build(self, dependencies, directory):
        entry = Path(self.sources) / self.entry
        opml = PACKAGE / 'view/opml.js'
        return (list_detail_script.plain_script() + '\n' + consent_kit.plain_script() + '\n' + saved_work.plain_script() + '\n' + opml.read_text(encoding='utf-8') + '\n'
                + entry.read_text(encoding='utf-8')).encode('utf-8'), [list_detail.SCRIPT, consent_kit.SCRIPT, saved_work.SCRIPT, opml, entry]


READER = ReaderRelease(view_id=READER_VIEW_ID, sources=PACKAGE / 'view', entry='reader.js',
    styles=(str(list_detail.STYLE), str(PACKAGE / 'view/viewer.css'), str(PACKAGE / 'view/reader.css')), prefix=PREFIX,
    html='<main id="rss-viewer"></main>', owner='RSSDataSource',
    bindings=({'id': LOCAL_REFERENCE, 'schemaDigest': digest(LOCAL_ENVELOPE)},),
    implementation=(str(PACKAGE / 'release.py'), str(PACKAGE / 'contracts.py'), str(PACKAGE / 'view/opml.js')),
    ai_actions=READER_ACTIONS, ai_titles=AI_TITLES)


def phema(publisher, owner=''):
    params = deepcopy(PARAMETERS)
    # The RSS source the reader browses and refreshes through; its own Local RSS until the user picks another.
    params['source_agent']['default'] = publisher
    refs = [{'id': LOCAL_REFERENCE, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': LOCAL_PULSE},
             'inputs': {}, 'interaction': {'inputSchema': deepcopy(LOCAL_ENVELOPE)}, 'refresh': {'trigger': 'manual'},
             'maxAgeSeconds': 0, 'timeoutSeconds': 120, 'onFailure': 'retain'}]
    document = {'id': VIEW_ID, 'name': NAME, 'description': DESCRIPTION, 'extensions': {'phemacast:ui': deepcopy(DOCUMENT_UI)},
        'design': {'schemaVersion': GRAMMAR, 'id': VIEW_ID, 'title': 'RSS Viewer', 'params': params, 'dataRequirements': [],
            'layout': {'id': 'rss-layout', 'type': 'grid', 'columns': 12, 'children': [
                {'id': 'reader', 'title': 'RSS Viewer', 'renderer': deepcopy(RENDERER),
                 'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 6}, 'media': READER.reference(publisher)}]}}}
    permissions = {'version': '1', 'references': [{'id': LOCAL_REFERENCE, 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': TRANSLATE_POINTS}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': KEY, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', KEY: permissions, 'phemacast:ports': deepcopy(PORTS)})
