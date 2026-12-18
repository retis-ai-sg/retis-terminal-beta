"""Graph View's immutable release and the Phema that opens it (plan: docs/plans/graph-view.md).

The view's modules and phemacast's graph and list-detail kits are joined into one plain script
(phemacast/agent_view/plain_modules.py), so Local Graph builds its release on the person's computer with no bundler.
The release holds no data: files are read in the view's frame, and graphs kept in AssetStorage come through the
Phema's one reference, `graph`.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Dict

from prompits.core.capabilities import digest
from phemacast.agent_view import list_detail
from phemacast.agent_view.contracts import CONFINED_CAPABILITY
from phemacast.agent_view.plain_modules import join
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY as PERMISSIONS
from phemacast.core.layout import GRAMMAR, from_layout

from . import contracts

PACKAGE = Path(__file__).resolve().parent
VIEW = PACKAGE / 'view'
KIT = PACKAGE.parent / 'agent_view' / 'kit'
LOCAL_PREFIX = '/local/v2/views/'  # where a local resource serves its view files, the only place a Terminal reads them
TITLE = 'Graph View'
DESCRIPTION = ('View and explore graph data, Neo4j Browser style: Neo4j JSON and Cypher results, GraphML, GEXF, GML, '
               'DOT, CSV and d3 JSON files, and graphs kept in AssetStorage.')
MESSAGES = {TITLE: {'zh-Hant': '圖形檢視'},
            DESCRIPTION: {'zh-Hant': '以 Neo4j Browser 的方式檢視與探索圖形資料：Neo4j JSON 與 Cypher 結果、GraphML、GEXF、GML、DOT、'
                                     'CSV 與 d3 JSON 檔案，以及存在 AssetStorage 的圖形。'}}
NAME_OF = {'type': 'string', 'minLength': 1, 'maxLength': 300}
LABEL_OF = {'type': 'string', 'minLength': 1, 'maxLength': 200}


def _action(identity, title, description, effect, properties, required=(), confirm='auto'):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {})},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': confirm, 'sourceModes': ['parameters']}


# What an AI app may ask Graph View to do (manifest extension phemacast:ai-actions); the view's own code runs each with
# the steps a click takes (view/graph-view.mjs `actions`). Never declared: opening a file (the browser allows a file
# dialog only from the person's own click), saving to AssetStorage (a durable write the person starts), pinning, moving
# or hiding nodes and relationships, and the toolbar's Undo, which takes those back (an AI app collapses what it
# expanded). The find box is the one field the view draws itself (Alvin, 2026-12-11, "Allow it
# (Recommended)"): everything typed there is reachable through `find`.
AI_ACTIONS = (
    _action('describe', 'Describe the graph',
            'Tells what Graph View shows: the graph open and its format or store, how many nodes and relationships it '
            'has and how many are shown, each label and relationship type with its count and style, the find and its '
            'matches, the chosen node or relationship with its properties, and up to 60 shown nodes by caption. '
            'Nothing changes.', 'read', {}),
    _action('open_sample', 'Open a sample graph',
            'Opens one of the built-in samples, as the Samples menu does: people (people, projects, skills and teams) '
            'or agents (agents, the pulses they offer and call, and the models they give).', 'view',
            {'sample': {'enum': ['people', 'agents']}}, ['sample']),
    _action('find', 'Find in the graph',
            'Finds nodes and relationships, as typing in the find box does: :Label, :A:B, key=value, key~text, '
            'age>30 (also <, >=, <=, !=), {key: "value"}, [:TYPE|OTHER], a MATCH pattern\'s labels, types and '
            'properties, or plain words, all of which must match. Matches are highlighted and the rest dimmed; only: '
            'true shows only the matches. An empty query clears the find.', 'view',
            {'query': {'type': 'string', 'maxLength': 300}, 'only': {'type': 'boolean'}}, ['query']),
    _action('select', 'Choose a node or relationship',
            'Chooses a node by its caption (narrowed by label if given), or with kind: relationship a relationship '
            'named "From -[TYPE]-> To", and shows its properties in the inspector, as clicking it does.', 'view',
            {'name': NAME_OF, 'label': LABEL_OF, 'kind': {'enum': ['node', 'relationship']}}, ['name']),
    _action('expand', 'Expand a node',
            "Shows a node's hidden neighbours, as double-clicking it does: at most the neighbours per expand that "
            'set_limits sets (100 unless changed), and its relationships hidden on their own. For a graph kept in '
            'AssetStorage they are read from there through your Terminal.', 'view',
            {'node': NAME_OF, 'label': LABEL_OF}, ['node']),
    _action('collapse', 'Collapse a node',
            'Hides the neighbours that expanding a node showed, unless something else still holds them, as '
            'double-clicking it again does.', 'view', {'node': NAME_OF, 'label': LABEL_OF}, ['node']),
    _action('set_style', 'Change a style',
            "Changes a label's colour (0 to 11), size (S, M, L, XL) or caption property, or a relationship type's "
            'colour, line width (S, M, L) or caption, as the legend\'s style popover does. For a label, first: true '
            'draws the nodes that carry it with other labels by this one first, and false no longer. Answers the '
            'style before and after; setting the earlier values undoes it (colour null gives back the default '
            'colour). The Terminal keeps styles for the next graph.', 'edit',
            {'label': LABEL_OF, 'type': LABEL_OF, 'color': {'type': ['integer', 'null'], 'minimum': 0, 'maximum': 11},
             'size': {'enum': ['S', 'M', 'L', 'XL']}, 'width': {'enum': ['S', 'M', 'L']}, 'first': {'type': 'boolean'},
             'caption': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                         'description': 'A property name, or <id> (a label) or <type> (a relationship type).'}}),
    _action('set_limits', 'Change the node limits',
            'Sets how many nodes show at first (100, 300, 500 or 1000) and how many hidden neighbours an expand adds '
            '(25, 50, 100 or 200), as the Settings panel does. A new first limit shows the open graph afresh with it. '
            'Answers the limits before and after; setting the earlier values undoes it. The Terminal keeps them.',
            'edit', {'initial': {'enum': [100, 300, 500, 1000]}, 'expand': {'enum': [25, 50, 100, 200]}}),
    _action('show_tab', 'Show a tab',
            'Shows the Graph, Graph + Table (both side by side, a choice in one choosing it in the other), Table or '
            'Text tab.', 'view', {'tab': {'enum': ['graph', 'both', 'table', 'text']}}, ['tab']),
    _action('fit', 'Fit the graph', 'Fits the shown graph to the window, as the ⤢ button does.', 'view', {}),
    # The Table tab is the list-detail kit's list: find and open rows as its filter and its rows do.
    *list_detail.ai_actions('rows', 'table rows', sorts=('name', 'what', 'kind', 'degree')),
)
# Each AI action's title in the Terminal's other languages, worded as the view's own labels (view/words.mjs).
AI_TITLES = {
    'Describe the graph': {'zh-Hant': '描述圖形', 'zh-Hans': '描述图形', 'ja': 'グラフを説明', 'es': 'Describir el grafo',
                           'fr': 'Décrire le graphe'},
    'Open a sample graph': {'zh-Hant': '開啟範例圖形', 'zh-Hans': '打开示例图形', 'ja': 'サンプルのグラフを開く',
                            'es': 'Abrir un grafo de ejemplo', 'fr': 'Ouvrir un graphe d’exemple'},
    'Find in the graph': {'zh-Hant': '在圖形中尋找', 'zh-Hans': '在图形中查找', 'ja': 'グラフ内を検索', 'es': 'Buscar en el grafo',
                          'fr': 'Rechercher dans le graphe'},
    'Choose a node or relationship': {'zh-Hant': '選擇節點或關係', 'zh-Hans': '选择节点或关系', 'ja': 'ノードまたはリレーションを選ぶ',
                                      'es': 'Elegir un nodo o una relación', 'fr': 'Choisir un nœud ou une relation'},
    'Expand a node': {'zh-Hant': '展開節點', 'zh-Hans': '展开节点', 'ja': 'ノードを展開', 'es': 'Expandir un nodo',
                      'fr': 'Déplier un nœud'},
    'Collapse a node': {'zh-Hant': '收合節點', 'zh-Hans': '收起节点', 'ja': 'ノードを折りたたむ', 'es': 'Contraer un nodo',
                        'fr': 'Replier un nœud'},
    'Change a style': {'zh-Hant': '變更樣式', 'zh-Hans': '更改样式', 'ja': 'スタイルを変更', 'es': 'Cambiar un estilo',
                       'fr': 'Modifier un style'},
    'Change the node limits': {'zh-Hant': '變更節點上限', 'zh-Hans': '更改节点上限', 'ja': 'ノード数の上限を変更',
                               'es': 'Cambiar los límites de nodos', 'fr': 'Modifier les limites de nœuds'},
    'Show a tab': {'zh-Hant': '顯示分頁', 'zh-Hans': '显示标签页', 'ja': 'タブを表示', 'es': 'Mostrar una pestaña',
                   'fr': 'Afficher un onglet'},
    'Fit the graph': {'zh-Hant': '顯示整個圖形', 'zh-Hans': '显示整个图形', 'ja': 'グラフ全体を表示', 'es': 'Ajustar el grafo',
                      'fr': 'Ajuster le graphe'},
    'Find table rows': {'zh-Hant': '尋找表格列', 'zh-Hans': '查找表格行', 'ja': '表の行を探す', 'es': 'Buscar filas de la tabla',
                        'fr': 'Trouver des lignes du tableau'},
    'Open one of the table rows': {'zh-Hant': '開啟表格列', 'zh-Hans': '打开表格行', 'ja': '表の行を開く',
                                   'es': 'Abrir una fila de la tabla', 'fr': 'Ouvrir une ligne du tableau'},
}


class JoinedRelease(ViewRelease):
    """Graph View's modules and phemacast's kits joined into one plain script, so the release is built the same way
    wherever Local Graph runs, with no bundler."""

    def build(self, dependencies, directory):
        script, files = join(Path(self.sources) / self.entry)
        return script.encode('utf-8'), files


def bindings():
    return ({'id': contracts.REFERENCE, 'schemaDigest': digest(contracts.ENVELOPE)},)


def release(prefix: str = LOCAL_PREFIX, owner: str = 'Local Graph') -> JoinedRelease:
    """Graph View's release, served under `prefix` (/local/v2/views/ for Local Graph)."""
    return JoinedRelease(view_id=contracts.VIEW_ID, sources=VIEW, entry='graph-view.mjs',
                         styles=(str(list_detail.STYLE), str(KIT / 'graph.css'), str(VIEW / 'graph-view.css')),
                         prefix=prefix, html='<main id="graph-view"></main>', owner=owner, bindings=bindings(),
                         ai_actions=AI_ACTIONS, ai_titles=AI_TITLES,
                         implementation=(str(Path(__file__).resolve()), str(PACKAGE / 'contracts.py'),
                                         str(PACKAGE / 'assets.py'), str(PACKAGE / 'agent.py')))


def phema(view: ViewRelease, agent_id: str, *, owner: str = '') -> Dict[str, Any]:
    """The Graph View Phema: one agent-view panel that follows Local Graph's current release, with one reference."""
    refs = [{'id': contracts.REFERENCE, 'kind': 'pulse', 'target': {'agentId': agent_id, 'pulse': contracts.PULSE},
             'inputs': {}, 'interaction': {'inputSchema': deepcopy(contracts.ENVELOPE)}, 'refresh': {'trigger': 'manual'},
             'maxAgeSeconds': 0, 'timeoutSeconds': 120, 'onFailure': 'unavailable'}]
    view_id = view.view_id
    document = {'id': view_id, 'name': TITLE, 'description': DESCRIPTION,
                'extensions': {'phemacast:ui': {'version': 1, 'defaultLocale': 'en', 'messages': deepcopy(MESSAGES)}},
                'design': {'schemaVersion': GRAMMAR, 'id': view_id, 'title': TITLE, 'params': {}, 'dataRequirements': [],
                           'layout': {'id': view_id + '-layout', 'type': 'grid', 'columns': 12, 'children': [{
                               'id': 'graph', 'title': TITLE,
                               'renderer': {'id': CONFINED_CAPABILITY['id'], 'version': '1.0.0'},
                               'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 6},
                               'media': view.reference(agent_id)}]}}}
    permissions = {'version': '1', 'references': [{'id': r['id'], 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': 0} for r in refs],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': PERMISSIONS, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', PERMISSIONS: permissions})


__all__ = ['AI_ACTIONS', 'AI_TITLES', 'DESCRIPTION', 'JoinedRelease', 'LOCAL_PREFIX', 'TITLE', 'bindings', 'phema',
           'release']
