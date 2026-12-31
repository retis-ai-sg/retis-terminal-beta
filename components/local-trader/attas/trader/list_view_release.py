"""Trader View: its immutable release, its Phema, and where each Trader serves them.

Trader View (list_ui/) lists the Traders the signed-in account owns, on Plaza and on this computer, with the chosen
one's profile and portrait, trading style, strategy list, state and connections. Its owner edits the profile, portrait,
style and strategy list there. A Trader on this computer's strategies each keep their own settings (tickers or a stock
pool, a template's parameters, position size, order type and Order Processor) and are started and stopped there as
Terminal scheduled runs (release 0.3 T9). The Positions and P&L tabs read one Trader's book from the Portfolio's ledger,
valued at the prices of the quote source the viewer chose (T10). When the account owns no Trader the view says where one
can be made, and why that place isn't available yet. Every Trader serves the view (Alvin, 2026-12-03: "Each Trader");
the list is phemacast's list-detail kit and the edits are its declarative controls.
"""
from copy import deepcopy
import logging
from pathlib import Path

from prompits.core.capabilities import digest
from phemacast.agent_view import chart_plain, list_detail
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.plain_modules import join
from phemacast.agent_view.release import BINDINGS, ViewRelease
from phemacast.core import owner_sets
from phemacast.core.composition_permissions import KEY as PERMISSIONS
from phemacast.core.layout import GRAMMAR, from_layout

from .list_view_contracts import DETAIL_REFERENCE, ENVELOPE, NAME, REFERENCE, VIEW_ID

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]
# A site's gateway forwards only view files under /api/<path>/<release>/<file> that the card names.
PREFIX = '/api/trader-list/view-releases/'
RETAINED = 4  # earlier releases kept served for views already open
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
TITLE = 'Trader View'
DESCRIPTION = ('The Traders you own, on Plaza and on this computer: each one\'s profile, portrait, trading style, '
               'strategies, state and connections, edited in place.')
MESSAGES = {TITLE: {'zh-Hant': '交易員檢視'},
            DESCRIPTION: {'zh-Hant': '你擁有的交易員，不論在 Plaza 或這台電腦：個人資料、頭像、交易風格、策略、狀態與連線，並可直接編輯。'}}
STYLES = ['adaptive', 'intraday', 'swing', 'position', 'long_term']
TRADER = {'type': 'string', 'maxLength': 100,
          'description': 'The Trader as the list names it; empty means the one chosen in the list.'}
PRODUCER_NAME = {'type': 'string', 'minLength': 1, 'maxLength': 120,
                 'description': 'A Strategy Producer as describe names it. Only a Trader on this computer changes it here.'}
STRATEGY_NAME = {'type': 'string', 'minLength': 1, 'maxLength': 160,
                 'description': 'A strategy of the Trader, by its label or name as describe gives it.'}
TICKERS = {'type': 'array', 'minItems': 1, 'maxItems': 20, 'items': {'type': 'string', 'minLength': 1, 'maxLength': 24,
                                                                       'pattern': '^[A-Za-z0-9][A-Za-z0-9.^=_-]{0,23}$'}}
SIZE = {'type': 'string', 'pattern': r'^\d{1,15}(?:\.\d{1,8})?$'}
# A strategy's run pays its Strategy Producer for each step (strategy_compute_live_step, 1 point unless its owner
# prices it otherwise), through the viewer's Terminal. A run's steps together may spend at most this many points per
# call (the Terminal's run escrow), as the Strategy Monitor's runs; every other operation of the view is free.
POINT_CEILING = 20
QUOTES = 'market.quotes.v1'
# Trader View in two parts (Alvin, 2026-12-11: "every trader has his own strategies"): `list`, the Traders, beside the
# chosen one's tabs, and `detail`, that Trader on a tab. The list part's page names the chosen Trader in `set_owner`
# (phemacast/core/owner_sets.py), so the detail and the Strategy Monitor and Strategy Builder tabs beside it show that
# Trader's own; Local Trader keeps each Trader's strategies and drafts.
PARTS = ('list', 'detail')
OWNER = {owner_sets.PAGE_VALUE: {'type': ['object', 'null'], 'title': 'Chosen Trader', 'default': None, 'readOnly': True,
                                 'properties': {'key': {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{1,64}$'},
                                                'name': {'type': 'string', 'maxLength': 160},
                                                'keeper': {'type': 'string', 'maxLength': 200}},
                                 'required': ['key', 'name'], 'additionalProperties': False}}
# Each part reads its own list of Traders: a part that makes, saves or removes one sets this mark, and the other part
# reads its list again (list_ui/traders.mjs CHANGED).
CHANGED = {'traders_changed': {'type': ['string', 'null'], 'title': 'Traders changed', 'default': None, 'readOnly': True,
                               'maxLength': 40}}
PART_TITLES = {'list': 'Traders', 'detail': 'Overview'}


def _action(identity, title, description, effect, properties, required=(), confirm='auto'):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {})},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': confirm, 'sourceModes': ['parameters']}


# What an AI app may ask this view to do (manifest extension phemacast:ai-actions); the view's own code runs each with
# the steps a click takes (list_ui/traders.mjs). Alvin chose on 2026-12-03 that AI apps may change a Trader's profile,
# style and strategy list here, each with an Allow card. Release 0.3 D24: an AI app may describe, add and edit a
# strategy's settings, each with an Allow card, and may Stop a run; it never Starts one, because a run spends points.
# Never declared: removing a strategy or reordering the list (a removal is a delete), a portrait (it is a picture the
# person chooses), Start, and the trading switch (it lets running strategies send orders).
AI_ACTIONS = (
    _action('describe', 'Describe the Traders',
            'Describes the Traders you own: each one\'s name, where it runs, style and state, and for the chosen one its '
            'profile, trading preferences, strategies with their markets, cash, running strategies and connections, '
            'and where a Trader can be made when you own none. Nothing changes.', 'read', {}),
    _action('refresh', 'Refresh', 'Reads your Traders again, as Refresh does.', 'view', {}),
    _action('edit_trader', 'Edit a Trader',
            'Changes one Trader\'s profile and trading style, as editing its fields and pressing Save does. Only the '
            'Trader\'s owner can. Leave out what stays the same.', 'edit',
            {'trader': TRADER,
             'name': {'type': 'string', 'minLength': 1, 'maxLength': 100},
             'brief_intro': {'type': 'string', 'maxLength': 2000},
             'style': {'type': 'string', 'maxLength': 2000, 'description': 'How the Trader describes its style, in words.'},
             'personality': {'type': 'string', 'maxLength': 4000},
             'preferences': {'type': 'string', 'maxLength': 4000},
             'trading_style': {'enum': STYLES, 'description': 'The holding horizon.'},
             'preferred_strategy': {'type': 'string', 'maxLength': 1000},
             'aggressiveness': {'type': 'integer', 'minimum': 0, 'maximum': 100},
             'risk_aversion': {'type': 'integer', 'minimum': 0, 'maximum': 100},
             'fill_messages': {'enum': ['order', 'each'], 'description': 'The messages its fills send through Retis '
                               'Notify: one per order, or one for each fill.'},
             'strategy_producer': PRODUCER_NAME},
            confirm='always'),
    _action('create_trader', 'Make a Trader on this computer',
            'Makes a Trader kept by Local Trader on this computer, as New Trader and Create do, with a name, a holding '
            'horizon and the Strategy Producer it reads its strategies from. Only where Local Trader runs.', 'edit',
            {'name': {'type': 'string', 'minLength': 1, 'maxLength': 100},
             'trading_style': {'enum': STYLES, 'description': 'The holding horizon.'},
             'strategy_producer': PRODUCER_NAME},
            ['name'], confirm='always'),
    _action('add_strategy', 'Add a strategy',
            'Adds a strategy to the end of the Trader\'s strategy list, as Add strategy does: one of your saved '
            'strategies from its Strategy Producer (for any market or one ticker), or, for a Trader on this computer, '
            'a template, a drawing from your Strategy Builder library or a strategy the Strategy Monitor tab keeps, '
            'with its tickers. It is added stopped. Only the Trader\'s owner can.', 'edit',
            {'trader': TRADER,
             'from': {'enum': ['producer', 'template', 'library', 'monitor'],
                      'description': 'producer: a saved strategy (the default); template; library: the Strategy Builder '
                                     'library; monitor: the Strategy Monitor tab.'},
             'strategy': {'type': 'string', 'minLength': 1, 'maxLength': 160,
                          'description': 'The strategy, template or drawing as Add strategy lists it.'},
             'ticker': {'type': 'string', 'maxLength': 80, 'description': 'A saved strategy\'s one ticker; empty for any market.'},
             'tickers': {**TICKERS, 'description': 'A template\'s, a drawing\'s or a Strategy Monitor strategy\'s tickers '
                                                   '(a Monitor strategy keeps its own when none are given).'},
             'label': {'type': 'string', 'maxLength': 160}},
            ['strategy'], confirm='always'),
    _action('edit_strategy', 'Edit a strategy\'s settings',
            'Changes the settings of one strategy of a Trader on this computer, as Settings and Save do: its tickers or '
            'stock pool, its template\'s parameters, the position size, the order type and the Order Processor its '
            'orders go to. The strategy must be stopped. It doesn\'t start it. Leave out what stays the same.', 'edit',
            {'trader': TRADER, 'strategy': STRATEGY_NAME, 'tickers': TICKERS,
             'stock_pool': {'type': 'string', 'minLength': 1, 'maxLength': 160, 'description': 'A stock pool by name, in place of tickers.'},
             'parameters': {'type': 'object', 'maxProperties': 40,
                            'description': 'The template\'s parameters by name, as describe lists them.',
                            'additionalProperties': {'type': ['number', 'boolean', 'string']}},
             'size_cash': {**SIZE, 'description': 'Cash for each entry, in the ticker\'s currency.'},
             'size_shares': {**SIZE, 'description': 'Shares for each entry, in place of cash.'},
             'order_type': {'enum': ['market', 'limit'], 'description': 'limit: at the signal\'s price.'},
             'order_processor': {'type': 'string', 'maxLength': 120,
                                 'description': 'The Order Processor by name; empty for signals only.'}},
            ['strategy'], confirm='always'),
    _action('stop_strategy', 'Stop a strategy',
            'Stops one running strategy of a Trader on this computer, as Stop does: it sends no more orders and its '
            'steps stop. Starting it again is only for its owner, in the view.', 'edit',
            {'trader': TRADER, 'strategy': STRATEGY_NAME}, ['strategy'], confirm='always'),
    _action('describe_positions', 'Describe a Trader\'s positions',
            'Describes one Trader\'s positions as its Portfolio\'s ledger, the book of record, has them: each '
            'ticker\'s quantity, average cost, last price, market value, unrealized and realized P&L and share of the '
            'budget, its cash and its resting orders, valued at the prices of the quote source this Phema uses. '
            'Virtual and live books are apart. Nothing changes.', 'read', {'trader': TRADER}),
    _action('describe_pnl', 'Describe a Trader\'s P&L',
            'Describes one Trader\'s P&L from its Portfolio\'s ledger: today, this month, this year and since start, '
            'each as realized, unrealized, fees and total, the same by strategy, and its drawdown: the deepest at a '
            'fill, and at the price now. Virtual and live books are apart. Nothing changes.', 'read', {'trader': TRADER}),
    # Release 0.3 T14: the Orders tab only reads here. Pausing, resuming, changing or cancelling an algo order is a click
    # in the view, never an AI action.
    _action('describe_algo_orders', 'Describe a Trader\'s orders',
            'Describes one Trader\'s orders at the Order Processors its strategies use, algo orders (TWAP, Iceberg, VWAP, '
            'Participation and the others) and plain ones: each one\'s ticker, side, quantity, limit, state and why, its '
            'filled share and average price, an algo order\'s urgency and price against its arrival price and the '
            'market\'s VWAP, and its children. '
            'status: active, ended or all (the default). Nothing changes.', 'read',
            {'trader': TRADER, 'status': {'enum': ['active', 'ended', 'all'], 'description': 'Which orders; all by default.'}}),
    # The Org tab only shows a Trader's organizations: Alvin, 2026-12-03, "any organization change should be done in
    # org trading view, not any other phema", so no AI action here changes one (set_trader_budget was dropped).
    _action('describe_org', 'Describe a Trader\'s organizations',
            'Describes the organizations a Trader belongs to and the ones you can see: each one\'s path, your role, its '
            'budget and what is free, and the Trader\'s budget, readiness and what it still needs there. Nothing changes: '
            'organizations are changed in the Organization Trading View.',
            'read', {'trader': TRADER}),
    *list_detail.ai_actions('traders', 'Traders', sorts=('name', 'place', 'state')),
)
# Each AI action's title in the Terminal's other languages, in the view's own words (list_ui/words.mjs: 交易員, 策略),
# so the Allow card reads in the person's language (contracts.ai_action_extensions refuses a title missing one).
AI_TITLES = {
    'Describe the Traders': {'zh-Hant': '說明交易員', 'zh-Hans': '说明交易员', 'ja': 'トレーダーを説明', 'es': 'Describir los Traders',
                             'fr': 'Décrire les Traders'},
    'Refresh': {'zh-Hant': '重新整理', 'zh-Hans': '刷新', 'ja': '再読み込み', 'es': 'Actualizar', 'fr': 'Actualiser'},
    'Edit a Trader': {'zh-Hant': '編輯交易員', 'zh-Hans': '编辑交易员', 'ja': 'トレーダーを編集', 'es': 'Editar un Trader',
                      'fr': 'Modifier un Trader'},
    'Make a Trader on this computer': {'zh-Hant': '在這台電腦建立交易員', 'zh-Hans': '在这台电脑创建交易员',
                                       'ja': 'このコンピュータにトレーダーを作成', 'es': 'Crear un Trader en este equipo',
                                       'fr': 'Créer un Trader sur cet ordinateur'},
    'Add a strategy': {'zh-Hant': '加入策略', 'zh-Hans': '加入策略', 'ja': '戦略を追加', 'es': 'Añadir una estrategia',
                       'fr': 'Ajouter une stratégie'},
    'Edit a strategy\'s settings': {'zh-Hant': '編輯策略設定', 'zh-Hans': '编辑策略设置', 'ja': '戦略の設定を編集',
                                     'es': 'Editar la configuración de una estrategia', 'fr': 'Modifier les réglages d’une stratégie'},
    'Stop a strategy': {'zh-Hant': '停止策略', 'zh-Hans': '停止策略', 'ja': '戦略を停止', 'es': 'Detener una estrategia',
                        'fr': 'Arrêter une stratégie'},
    'Describe a Trader\'s positions': {'zh-Hant': '說明交易員的部位', 'zh-Hans': '说明交易员的持仓', 'ja': 'トレーダーのポジションを説明',
                                        'es': 'Describir las posiciones de un Trader', 'fr': 'Décrire les positions d’un Trader'},
    'Describe a Trader\'s P&L': {'zh-Hant': '說明交易員的損益', 'zh-Hans': '说明交易员的损益', 'ja': 'トレーダーの損益を説明',
                                  'es': 'Describir las pérdidas y ganancias de un Trader', 'fr': 'Décrire les résultats d’un Trader'},
    'Describe a Trader\'s orders': {'zh-Hant': '說明交易員的委託', 'zh-Hans': '说明交易员的委托',
                                     'ja': 'トレーダーの注文を説明', 'es': 'Describir las órdenes de un Trader',
                                     'fr': 'Décrire les ordres d’un Trader'},
    'Describe a Trader\'s organizations': {'zh-Hant': '說明交易員的組織', 'zh-Hans': '说明交易员的组织',
                                            'ja': 'トレーダーの組織を説明', 'es': 'Describir las organizaciones de un Trader',
                                            'fr': 'Décrire les organisations d’un Trader'},
    'Find Traders': {'zh-Hant': '尋找交易員', 'zh-Hans': '查找交易员', 'ja': 'トレーダーを探す', 'es': 'Buscar Traders',
                     'fr': 'Rechercher des Traders'},
    'Open one of the Traders': {'zh-Hant': '開啟其中一位交易員', 'zh-Hans': '打开其中一位交易员', 'ja': 'トレーダーを1人開く',
                                'es': 'Abrir uno de los Traders', 'fr': 'Ouvrir l’un des Traders'},
}

class JoinedRelease(ViewRelease):
    """Trader View's modules and phemacast's kits joined into one plain script (phemacast/agent_view/plain_modules.py),
    so the release is built the same way by a Trader on a site and by Local Trader on a computer with no esbuild. The
    chart kit goes first as its own plain script (chart_plain.py, `globalThis.phemacastChart`), for the P&L tab."""

    def build(self, dependencies, directory):
        script, files = join(Path(self.sources) / self.entry)
        return (chart_plain.plain_script() + script).encode('utf-8'), [*chart_plain.MODULES, Path(chart_plain.__file__), *files]


def release(prefix=PREFIX, owner='Trader Persona'):
    """Trader View's release, served under `prefix`: a site's gateway path for a Trader, /local/v2/views/ for Local
    Trader."""
    return JoinedRelease(
        view_id=VIEW_ID, sources=PACKAGE / 'list_ui', entry='host-entry.mjs',
        styles=(str(list_detail.STYLE), str(chart_plain.STYLE), str(PACKAGE / 'list_ui/traders.css')),
        prefix=prefix, live_rows=True,
        html='<main id="trader-list"></main>', owner=owner,
        bindings=tuple({'id': key, 'schemaDigest': digest(ENVELOPE)} for key in (REFERENCE, DETAIL_REFERENCE)),
        parameters={'part': {'enum': list(PARTS)}},
        ai_actions=AI_ACTIONS, ai_titles=AI_TITLES,
        implementation=(__file__, str(PACKAGE / 'list_view_contracts.py'), str(PACKAGE / 'list_view_channel.py'),
                        str(PACKAGE / 'list_view_org.py'), str(PACKAGE / 'list_view_strategies.py'),
                        str(PACKAGE / 'list_view_book.py'), str(PACKAGE / 'list_view_algos.py'),
                        str(PACKAGE / 'pinned_contracts.json'),
                        ))


RELEASE = release()


def earlier(destination, publisher, origin):
    """Earlier releases of this publisher at this origin, newest first: (folder, manifest)."""
    found = []
    folders = sorted((p for p in Path(destination).iterdir() if p.is_dir() and not p.name.startswith('.')),
                     key=lambda p: p.stat().st_mtime, reverse=True) if Path(destination).is_dir() else []
    for folder in folders:
        try:
            directory, manifest = RELEASE.load(folder, publisher)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if manifest['origin'] == origin and manifest['release'] == folder.name:
            found.append((directory, manifest))
    return found


def publish(trader):
    """Capture Trader View for this Trader's identity, serve it with a few earlier releases, and name it on the card.

    Called when the Trader registers; a failure is logged and leaves the Trader serving its pulses without the view.
    """
    publisher = str(getattr(trader, 'agent_id', '') or '')
    current = getattr(trader, 'list_view_manifest', None)
    if not publisher:
        return None
    if current and current['publisher']['agentId'] == publisher:
        RELEASE.advertise(trader.agent_card, current)
        return current
    try:
        origin = str(trader.agent_card.get('address') or f'http://127.0.0.1:{trader.port}').rstrip('/')
        destination = Path(trader.trader_store.path).parent / 'trader-list-releases'
        directory, manifest = RELEASE.capture(publisher, origin, destination, dependencies=None)
        served = getattr(trader, 'list_view_served', set())
        for folder, saved in [(directory, manifest), *earlier(destination, publisher, origin)[:RETAINED]]:
            if saved['release'] not in served:
                RELEASE.serve(trader.app, folder, saved['release'])
                served.add(saved['release'])
        trader.list_view_served = served
        RELEASE.advertise(trader.agent_card, manifest)
        trader.list_view_manifest = manifest
        return manifest
    except Exception as exc:  # the Trader keeps serving its pulses without this view
        logging.getLogger(__name__).error('Trader View is not advertised: %s', exc)
        trader.list_view_unavailable = str(exc)[:500]
        return None


def _media(publisher, part, reference):
    """The view's node media, binding only the reference this part calls."""
    media = RELEASE.reference(publisher, {'part': part} if part else None)
    declared = media['extensions'][BINDINGS]
    declared['bindings'] = [row for row in declared['bindings'] if row['id'] == reference]
    return media


def phema(publisher, owner='', extensions=None, part=''):
    """The Trader View Phema for one publisher (or a catalog placeholder the App Consultant fills when it is opened).
    It follows the publisher's current release, so it never changes when the view does. `part` ('list' or 'detail')
    draws one of its two parts; the list part's page names the chosen Trader (OWNER)."""
    if part and part not in PARTS:
        raise ValueError('Trader View has a list part and a detail part.')
    title = PART_TITLES.get(part, TITLE)
    # Each part calls through its own reference (the Terminal runs one call at a time on one), the same pulse.
    reference = DETAIL_REFERENCE if part == 'detail' else REFERENCE
    refs = [{'id': reference, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': NAME}, 'inputs': {},
             'interaction': {'inputSchema': deepcopy(ENVELOPE)}, 'refresh': {'trigger': 'manual'},
             'maxAgeSeconds': 0, 'timeoutSeconds': 90, 'onFailure': 'unavailable',
             # The Positions tab reads quotes from the source chosen for this schema (one source per schema).
             'dataModels': [{'id': QUOTES, 'label': 'Quotes'}]}]
    identity = VIEW_ID + ('-' + part if part else '')
    words = {**deepcopy(MESSAGES), 'Traders': {'zh-Hant': '交易員'}, 'Overview': {'zh-Hant': '概要'},
             'Chosen Trader': {'zh-Hant': '選取的交易員'}, 'Traders changed': {'zh-Hant': '交易員變更'}}
    document = {'id': identity, 'name': title if part else TITLE, 'description': DESCRIPTION,
                'extensions': {'phemacast:ui': {'version': 1, 'defaultLocale': 'en', 'messages': words}},
                'design': {'schemaVersion': GRAMMAR, 'id': identity, 'title': title,
                           'params': {**deepcopy(OWNER), **deepcopy(CHANGED)} if part == 'list' else {}, 'dataRequirements': [],
                           'layout': {'id': identity + '-layout', 'type': 'grid', 'columns': 12, 'children': [{
                               'id': 'trader-list' + ('-' + part if part else ''), 'title': title, 'renderer': deepcopy(RENDERER),
                               'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 6},
                               'media': _media(publisher, part, reference)}]}}}
    # Reading is free and saving costs nothing; a strategy's run step pays its Strategy Producer (POINT_CEILING). The
    # Terminal classes every pulse as an action and refuses one marked public, so the reference is private like every
    # agent view's.
    permissions = {'version': '1', 'references': [{'id': reference, 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': POINT_CEILING}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': PERMISSIONS, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', PERMISSIONS: permissions, **deepcopy(extensions or {})})
