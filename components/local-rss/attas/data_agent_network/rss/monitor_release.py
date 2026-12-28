"""Local RSS's News Monitor: its Phema and its immutable view release (view/monitor.js).

The Phema has two parts, as Local Alerts' has: a query bar drawn by the Terminal's own controls (phemacast's declarative
controls, so an AI app the person approved reaches it through the Terminal's `controls` and `use_control` tools), kept
as the window's page values, and the monitor view, which reads those values and lists the stories beside the chosen
one (phemacast's list-detail kit). The view draws no input fields of its own (AGENTS.md "AI apps can reach data entry").

The stock is linked: the Phema publishes and takes its `instrument` page value as an `instrument` port, so a monitor in
a link group follows the stock picked on a linked page (a stock page, a chart, a watchlist) and choosing a stock on a
story sends it to them: on its own, and as a list of one (`selected`) for pages that take a list, as the Stock page does. The viewer decides which pages are linked.
"""
from copy import deepcopy
from pathlib import Path

from prompits.core.capabilities import digest
from phemacast.agent_view import list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY
from phemacast.core.layout import GRAMMAR, from_layout

from .contracts import LOCAL_ENVELOPE, LOCAL_PULSE, LOCAL_REFERENCE, MONITOR_QUERY, MONITOR_VIEW_ID, MONITOR_WHEN
from .release import PREFIX, ai_action

PACKAGE = Path(__file__).resolve().parent
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
CONTROL_PANEL = {'id': 'phemacast:control.panel', 'version': '1.0.0'}
# A Terminal takes a new copy of the Phema only when this goes up; a test pins each revision's digest.
PHEMA_REVISION = 4  # 2: its settings' choices in Chinese. 3: the stock also goes to linked pages as a list of one.
# 4: one source chosen with its chip is kept as `outlet`, beside the kind in `source`
TITLE = 'News Monitor'
DESCRIPTION = ('One list of news for a stock, a topic or a source: your RSS subscriptions, news and TWSE/TPEx announcements '
               'from your sources, with the tags your analysts gave them. Follows the stock of linked pages.')
WHEN_TEXT = {'': 'Any time', 'today': 'Today', '24h': 'Last 24 hours', '3d': 'Last 3 days', '7d': 'Last 7 days', '30d': 'Last 30 days'}
SOURCE_TEXT = {'': 'All sources', 'rss': 'RSS subscriptions', 'news': 'Source news', 'announcements': 'Announcements'}
MESSAGES = {TITLE: '新聞監測', 'today': '今天',
            DESCRIPTION: '一份新聞清單，可依個股、主題或來源篩選：您的 RSS 訂閱、來源的新聞與證交所／櫃買中心重大訊息，附分析師給的標記。'
                         '跟隨連結頁面的個股。',
            'Stock': '個股', 'Topic': '主題', 'Source': '來源', 'Words': '關鍵字', 'Since': '期間', 'News query': '新聞查詢',
            'e.g. 2330.TW': '例如 2330.TW', 'An analyst tag': '分析師標記', 'Any time': '不限', 'Today': '今天',
            'Last 24 hours': '最近 24 小時', 'Last 3 days': '最近 3 天', 'Last 7 days': '最近 7 天', 'Last 30 days': '最近 30 天',
            'All sources': '所有來源', 'RSS subscriptions': 'RSS 訂閱', 'Source news': '來源新聞', 'Announcements': '重大訊息',
            'Stories': '新聞', 'Selected': '已選取', 'One source': '單一來源'}
PARAMETERS = {
    'instrument': {**deepcopy(MONITOR_QUERY['instrument']), 'title': 'Stock', 'default': ''},
    'topic': {**deepcopy(MONITOR_QUERY['topic']), 'title': 'Topic', 'default': ''},
    'source': {**deepcopy(MONITOR_QUERY['source']), 'title': 'Source', 'default': ''},
    # One source chosen with its chip (rss:<group>, news:<source>), of the kind `source` names; the Source menu lists only
    # the kinds, so it shows the kind meanwhile rather than going blank. The view keeps it.
    'outlet': {**deepcopy(MONITOR_QUERY['source']), 'title': 'One source', 'default': ''},
    'words': {**deepcopy(MONITOR_QUERY['words']), 'title': 'Words', 'default': ''},
    'when': {'enum': list(MONITOR_WHEN), 'title': 'Since', 'default': '3d'},
    # The stock as a list of one, for linked pages that take a list (the Stock page); the view keeps it.
    'selected': {'type': 'array', 'title': 'Selected', 'items': {'type': 'string', 'maxLength': 40}, 'maxItems': 1, 'default': []},
}
# The stock follows linked pages both ways; the other values stay this window's own.
PORTS = {'publishes': [{'name': 'instrument', 'type': 'instrument', 'title': {'en': 'Stock', 'zh-Hant': '個股'},
                        'from': {'$param': '/instrument'}},
                       {'name': 'instruments', 'type': 'instruments', 'title': {'en': 'Stock', 'zh-Hant': '個股'},
                        'from': {'$param': '/selected'}}],
         'subscribes': [{'name': 'instrument', 'type': 'instrument', 'title': {'en': 'Stock', 'zh-Hant': '個股'},
                         'to': '/instrument'}],
         'share': {'instrument': 'readWrite', 'topic': 'read', 'source': 'read', 'outlet': 'read', 'words': 'read', 'when': 'read',
                   'selected': 'read'}}


def label(name, text):
    return {'type': 'label', 'name': name, 'text': text}


def bound(kind, name, state, **properties):
    return {'type': kind, 'name': name, 'dataBindings': {state: {'$param': '/' + name}}, **properties}


def items(pairs):
    return [{'text': text, 'value': value} for value, text in pairs]


# The query bar: each field with its label before it, in one wrapping row.
QUERY = {'type': 'panel', 'name': 'news_query', 'controls': [
    label('instrument_label', 'Stock'),
    bound('textBox', 'instrument', 'text', placeholderText='e.g. 2330.TW', maxLength=40),
    label('topic_label', 'Topic'),
    bound('textBox', 'topic', 'text', placeholderText='An analyst tag', maxLength=60),
    label('source_label', 'Source'),
    bound('comboBox', 'source', 'selectedValue', dropDownStyle='dropDownList', items=items(SOURCE_TEXT.items())),
    label('words_label', 'Words'),
    bound('textBox', 'words', 'text', maxLength=80),
    label('when_label', 'Since'),
    bound('comboBox', 'when', 'selectedValue', dropDownStyle='dropDownList', items=items(WHEN_TEXT.items())),
]}


class MonitorRelease(ViewRelease):
    """phemacast's list-detail kit and monitor.js in one script, without a bundler."""

    def build(self, dependencies, directory):
        entry = Path(self.sources) / self.entry
        return (list_detail_script.plain_script() + '\n' + entry.read_text(encoding='utf-8')).encode('utf-8'), [list_detail.SCRIPT, entry]


# What an AI app may ask this view to do (manifest extension phemacast:ai-actions); view/monitor.js runs each with the
# steps a click takes. Showing a query changes only this window's page values (the query bar); choosing a story's stock
# also sends it to linked pages. A news alert is kept by Local Alerts on this computer and spends nothing: an edit.
# Never declared: opening a story's page in the browser (`show` answers with its address).
QUERY_FIELDS = {
    'instrument': {**deepcopy(MONITOR_QUERY['instrument']), 'description': 'A stock as its sources name it (2330.TW, 6488.TWO), or empty for all.'},
    'topic': {**deepcopy(MONITOR_QUERY['topic']), 'description': 'A topic: an analyst tag or a feed tag, as describe lists them; empty for all.'},
    'source': {**deepcopy(MONITOR_QUERY['source']), 'description': 'rss, news or announcements, or one source as describe lists it '
               '(its key); empty for all.'},
    'words': {**deepcopy(MONITOR_QUERY['words']), 'description': 'Words the headline or summary must have; empty for none.'},
    'when': {'enum': list(MONITOR_WHEN), 'description': 'How recent: empty for any time, today, or the last 24 hours, 3, 7 or 30 days.'},
}
STORY = {'type': 'string', 'minLength': 1, 'maxLength': 500, 'description': 'A story, by its headline as describe lists it.'}
VIEW_ACTIONS = (
    ai_action('describe', 'Describe the News Monitor',
              'Lists the query (stock, topic, source, words, since), the stories it found (headline, time, source, stocks, '
              'tags), the sources and topics there are with their counts, the story open and any notes on sources that '
              'did not answer. Nothing changes.', 'read', {}),
    ai_action('show', 'Show news',
              'Sets the query, as the query bar does, and lists the stories it finds; or opens a story, as choosing it does, '
              'and answers with its headline, time, source, address, stocks, tags and text. Only what is named changes.',
              'view', {**QUERY_FIELDS, 'story': STORY}, minProperties=1),
    ai_action('follow_stock', 'Follow one of a story\'s stocks',
              'Makes one of the open story\'s stocks the query\'s stock, as choosing its chip does, and sends it to the '
              'linked pages.', 'view', {'stock': {**deepcopy(MONITOR_QUERY['instrument']), 'minLength': 1}}, ['stock']),
    ai_action('refresh', 'Refresh', 'Reads the news again now, as Refresh does: your sources\' news as well as Local RSS. Free.',
              'run', {}),
    ai_action('add_news_alert', 'Alert on this news',
              'Has Local Alerts on this computer notify you when an analyst tags a new story with the query\'s topic, or a '
              'story an analyst tagged has its words in the headline or summary (or the ones given), for its stock if any, '
              'as Alert on this does. It checks Local Analyst every few minutes, also while the Terminal is closed. Needs a '
              'topic or words. Free.', 'edit',
              {**{k: v for k, v in QUERY_FIELDS.items() if k in ('instrument', 'topic', 'words')}, 'name': {'type': 'string', 'maxLength': 80,
               'description': 'A name for the alert; empty uses the stock, tag and words.'}}),
    *list_detail.ai_actions('stories', 'stories', sorts=('title', 'time', 'source')),
)
AI_TITLES = {
    'Describe the News Monitor': {'zh-Hant': '說明新聞監測', 'zh-Hans': '说明新闻监测', 'ja': 'ニュースモニターを説明',
                                  'es': 'Describir el monitor de noticias', 'fr': 'Décrire le moniteur d’actualités'},
    'Show news': {'zh-Hant': '顯示新聞', 'zh-Hans': '显示新闻', 'ja': 'ニュースを表示', 'es': 'Mostrar noticias', 'fr': 'Afficher les actualités'},
    "Follow one of a story's stocks": {'zh-Hant': '跟隨新聞中的個股', 'zh-Hans': '跟随新闻中的个股', 'ja': '記事の銘柄を追う',
                                       'es': 'Seguir un valor de la noticia', 'fr': 'Suivre une valeur de l’article'},
    'Refresh': {'zh-Hant': '更新', 'zh-Hans': '更新', 'ja': '更新', 'es': 'Actualizar', 'fr': 'Actualiser'},
    'Alert on this news': {'zh-Hant': '為此新聞設定警示', 'zh-Hans': '为此新闻设置警示', 'ja': 'このニュースにアラート',
                           'es': 'Alertar sobre estas noticias', 'fr': 'Alerter sur ces actualités'},
    'Find stories': {'zh-Hant': '尋找新聞', 'zh-Hans': '查找新闻', 'ja': '記事を検索', 'es': 'Buscar noticias', 'fr': 'Chercher des articles'},
    'Open one of the stories': {'zh-Hant': '開啟新聞', 'zh-Hans': '打开新闻', 'ja': '記事を開く', 'es': 'Abrir una noticia',
                                'fr': 'Ouvrir un article'},
}

MONITOR = MonitorRelease(view_id=MONITOR_VIEW_ID, sources=PACKAGE / 'view', entry='monitor.js',
                         styles=(str(list_detail.STYLE), str(PACKAGE / 'view/monitor.css')), prefix=PREFIX,
                         html='<main id="news-monitor"></main>', owner='RSSDataSource',
                         bindings=({'id': LOCAL_REFERENCE, 'schemaDigest': digest(LOCAL_ENVELOPE)},),
                         implementation=(str(PACKAGE / 'monitor_release.py'), str(PACKAGE / 'contracts.py')),
                         ai_actions=VIEW_ACTIONS, ai_titles=AI_TITLES)


def phema(publisher, owner=''):
    refs = [{'id': LOCAL_REFERENCE, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': LOCAL_PULSE}, 'inputs': {},
             'interaction': {'inputSchema': deepcopy(LOCAL_ENVELOPE)}, 'refresh': {'trigger': 'manual'},
             'maxAgeSeconds': 0, 'timeoutSeconds': 120, 'onFailure': 'retain'}]
    ui = {'version': 1, 'defaultLocale': 'en', 'messages': {key: {'zh-Hant': value} for key, value in MESSAGES.items()}}
    document = {'id': MONITOR_VIEW_ID, 'name': TITLE, 'description': DESCRIPTION, 'extensions': {'phemacast:ui': ui},
        'design': {'schemaVersion': GRAMMAR, 'id': MONITOR_VIEW_ID, 'title': TITLE, 'params': deepcopy(PARAMETERS),
            'dataRequirements': [],
            'layout': {'id': 'news-monitor-layout', 'type': 'grid', 'columns': 12, 'children': [
                {'id': 'news-query', 'title': 'News query', 'renderer': deepcopy(CONTROL_PANEL),
                 'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 1}, 'media': deepcopy(QUERY)},
                {'id': 'stories', 'title': 'Stories', 'renderer': deepcopy(RENDERER),
                 'position': {'column': 1, 'row': 2, 'columnSpan': 12, 'rowSpan': 5}, 'media': MONITOR.reference(publisher)}]}}}
    # Reading news is free; other sources' news is fetched by the person's Terminal from sources on their account.
    permissions = {'version': '1', 'references': [{'id': LOCAL_REFERENCE, 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': 0}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': KEY, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', KEY: permissions, 'phemacast:ports': deepcopy(PORTS)})


__all__ = ['MONITOR', 'PHEMA_REVISION', 'TITLE', 'phema']
