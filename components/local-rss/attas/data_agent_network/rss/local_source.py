"""RSS and Atom feeds as a Data Source: the public feeds a user adds, read by the computer this source runs on.

`rss.read_feeds` reads the feeds a request sends; `rss_fetch`, the pulse the RSS Viewer asks for, runs the same code.
`rss.feeds`, `rss.news_list`, `rss.article` and `rss.stock_news` read the source's default feeds (defaults.py, news.py).
`rss.groups` lists the reviewed feed group directory (groups.py, feed_groups.json) by language and topic.

This is the source Local RSS runs (scripts/run_local_rss.py), and the one its site copy builds on: rss/source.py, with
the catalog's definitions and what only a site does, which no package for a user's computer ships. The catalog both
publish is the committed one under catalogs/rss/.

Local RSS, the copy on the user's own computer, keeps that user's subscriptions and their articles in its state folder
(subscriptions.py, library.py; AGENTS.md: a local service may keep its user's data) and reads the subscribed feeds in
the background at their frequencies. Its RSS Viewer calls `rss_local` for them, and for every RSS source the user can
reach, which it asks the Terminal for (a data request).

Most HTTP sources call a fixed list of vendor hosts. An RSS reader reads whatever public feed its user adds, so
feeds.py stands in for that list: public addresses only, the checked address pinned at every hop, no HTTPS-to-HTTP
redirect, 1 MB and 12 s per feed. An rss.read_feeds call keeps nothing: it carries the feeds it reads. The default feeds
are public and the same for everyone; news.py keeps their last reads in memory for a few minutes. Only Local RSS keeps
a user's subscriptions and articles; the site copy keeps no one's.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, Mapping

from fastapi import HTTPException

from ..canonical.sources import rss as _canonical  # noqa: F401  its rows; the package carries no other vendor's
from ..scaffold.models import EndpointExecutionResult
from ..scaffold.source_base import AbstractDataSource
from .contracts import (ARTICLE_INPUT, FEEDS_INPUT, GROUPS_ENDPOINT_ID, GROUPS_INPUT, NEWS_LIST_INPUT, PULSE,
                        STOCK_NEWS_INPUT, VIEW_ID, MONITOR_VIEW_ID, check, checked, definition)
from .feeds import fetch, read_feeds
from .news import News
from . import local as local_operations

VENDOR_ID = 'rss'
ENDPOINT_ID = 'rss.read_feeds'
FEEDS_ENDPOINT, NEWS_LIST_ENDPOINT, ARTICLE_ENDPOINT, STOCK_NEWS_ENDPOINT = 'rss.feeds', 'rss.news_list', 'rss.article', 'rss.stock_news'
GROUPS_ENDPOINT = GROUPS_ENDPOINT_ID
SYMBOLOGY = {'contract_version': 'source-symbology/1', 'status': 'not_applicable', 'input_types': [], 'output_types': [],
             'notes': 'Reads feeds by their public address; no instrument symbology.', 'evidence': []}


class RSSDataSource(AbstractDataSource):
    # What a paired device may do with Local RSS (phemacast/network/paired.py): reading stories, or changing what this
    # computer keeps (subscriptions, notes, translations, refreshed stories). Only in the local descriptor.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Read articles', 'level': 'read', 'description': 'Read feeds, stories, groups, tags and notes, and search them in the News Monitor.',
         'operations': ['rss_fetch', *['rss_local:rss_sources', 'rss_local:rss_subscriptions', 'rss_local:rss_articles', 'rss_local:rss_article', 'rss_local:rss_directory', 'rss_local:rss_llms', 'rss_local:rss_stores', 'rss_local:rss_tags', 'rss_local:rss_note', 'rss_local:rss_monitor']]},
        {'name': 'Feeds and notes', 'level': 'write',
         'description': 'Follow, add, change and remove feeds, refresh them, translate stories, save notes, and add an alert '
                        'on a News Monitor query (Local Alerts on the computer keeps and watches it).',
         'operations': ['rss_local:rss_refresh', 'rss_local:rss_follow', 'rss_local:rss_set_group', 'rss_local:rss_add_feed', 'rss_local:rss_update_feed', 'rss_local:rss_remove_feed', 'rss_local:rss_import', 'rss_local:rss_translate', 'rss_local:rss_save_note', 'rss_local:rss_news_alert']},
    ]
    """Public RSS and Atom feeds. `getter(url, validators)` stands in for feeds.fetch in tests and checks."""

    def __init__(self, config=None, *, getter=None, **kwargs):
        self.feed_getter = getter or fetch
        self.news = News(self.feed_getter)
        # Local RSS keeps its user's subscriptions and articles in its state folder. They exist before the base class,
        # which sets up the local resource (local_extras) inside its own __init__.
        state = config.get('subscriptions_state') if isinstance(config, Mapping) else None
        # Its reads go through this source's feed getter as it is at the time (tests stand one in after building).
        self.local = local_operations.Local(state, getter=lambda url, validators: self.feed_getter(url, validators)) if state else None
        super().__init__(config=config, **kwargs)
        # rss_fetch is what the RSS Viewer asks; it runs the same read as data_fetch rss.read_feeds.
        self.supported_pulses.append(definition())
        self.agent_card.setdefault('meta', {})['supported_pulses'] = self.supported_pulses

    def source_profile(self) -> Mapping[str, Any]:
        configured = self._config_data.get('source_profile') if isinstance(self._config_data.get('source_profile'), Mapping) else {}
        profile = {
            'source_id': VENDOR_ID, 'source_name': 'RSS Data Source', 'provider': 'Public RSS and Atom feeds',
            'description': 'Public RSS 2.0, RSS 1.0 (RDF) and Atom feeds the user adds, read as plain-text articles.',
            'translations': {'zh-Hant': {'description': '使用者新增的公開 RSS 2.0、RSS 1.0（RDF）與 Atom 訂閱，以純文字文章讀取。'}},
            'symbology': {**copy.deepcopy(SYMBOLOGY), 'evidence': [f'attas/data_agent_network/catalogs/{VENDOR_ID}/manifest.json']},
            'connectivity': {'status': 'configured', 'transport': 'https', 'pulse_name': 'data_availability',
                             'authentication': 'No key is required.', 'configuration_required': [],
                             'notes': ['Reads only public addresses on the standard ports; private, local and '
                                       'redirected-to-HTTP addresses are refused.']},
            'coverage': {'asset_classes': []},
            'entitlement': {'status': 'provider-terms', 'allowed_output_forms': ['request-scoped provider response'],
                            'notes': ['Feed content belongs to its publishers and comes under their terms.']},
        }
        return {**profile, **copy.deepcopy(dict(configured)),
                'symbology': copy.deepcopy(dict(configured.get('symbology') or profile['symbology']))}

    def data_access_status(self) -> Dict[str, Any]:
        """Ready, as other keyless sources are (yfinance): a Terminal offers a source for a model, in the Watch or a
        panel's source choice, only when its card says it can attempt a fetch."""
        configured = self._configured_data_access()
        if configured is not None:
            return self._normalized_data_access(configured)
        return self._normalized_data_access(
            fetch_ready=True, attempt_ready=True, credential_required=False, credential_configured=False,
            verification='public', reason='Reads public RSS and Atom feeds without a credential.')

    def execute_endpoint(self, endpoint, parameters, auth_context):
        def answer(status, **extra):
            return EndpointExecutionResult(status=status, endpoint_id=endpoint.endpoint_id,
                                           data_schema=endpoint.response_schema, cost=endpoint.cost, **extra)
        run = {ENDPOINT_ID: self._read_feeds, FEEDS_ENDPOINT: self._feeds, NEWS_LIST_ENDPOINT: self._news_list,
               ARTICLE_ENDPOINT: self._article, STOCK_NEWS_ENDPOINT: self._stock_news,
               GROUPS_ENDPOINT: self._groups}.get(endpoint.operation)
        if run is None:
            return answer('not_executable', error='This source answers only its catalog endpoints.')
        try:
            return answer('completed', data=run(dict(parameters or {})))
        except ValueError as error:
            return answer('failed', error=str(error))

    def _read_feeds(self, parameters):
        request = check(parameters)
        return read_feeds(request['feeds'], request.get('limit', 20), getter=self.feed_getter)

    def _feeds(self, parameters):
        return self.news.feeds(checked(FEEDS_INPUT, parameters, 'feeds').get('tags', ()))

    def _news_list(self, parameters):
        request = checked(NEWS_LIST_INPUT, parameters, 'news list')
        return self.news.news_list(request.get('tags', ()), request.get('feeds'), request.get('limit', 30))

    def _article(self, parameters):
        request = checked(ARTICLE_INPUT, parameters, 'article')
        return self.news.article(request['feed'], request['id'])

    def _groups(self, parameters):
        from .groups import groups
        request = checked(GROUPS_INPUT, parameters, 'feed groups')
        return groups(request.get('language'), request.get('topic'), request.get('query'))

    def _stock_news(self, parameters):
        request = checked(STOCK_NEWS_INPUT, parameters, 'stock news')
        return self.news.stock_news(request['keyword'], request.get('aliases', ()), request.get('tags', ()),
                                    request.get('limit', 20))

    def fetch_pulse_payload(self, pulse_name, input_data, pulse_definition):
        if pulse_name == local_operations.LOCAL_PULSE:
            if self.local is None:
                raise HTTPException(404, 'This RSS source keeps no subscriptions.')
            return self.local.dispatch({key: value for key, value in dict(input_data or {}).items() if key != '_caller'})
        if pulse_name != PULSE:
            return super().fetch_pulse_payload(pulse_name, input_data, pulse_definition)
        # Plaza adds verified caller context; it is never a feed input.
        data = {key: value for key, value in dict(input_data or {}).items() if key != '_caller'}
        result = self.data_fetch({'endpoint_id': ENDPOINT_ID, 'parameters': data, 'canonical': False})
        if result.get('status') != 'completed':
            raise HTTPException(422, str(result.get('error') or 'Invalid RSS request.'))
        return {'response': result['data']}

    def local_extras(self, config) -> Mapping[str, Any]:
        """What this source's local resource offers beside the data pulses (local_resources.source_local): rss_fetch and,
        when it keeps subscriptions, rss_local; the RSS Viewer's Phema and its two view releases (the reader its Phema
        names now, and the earlier viewer that copies from before revision 5 still name), and, when it keeps
        subscriptions, the News Monitor's Phema and view (monitor_release.py). Releases are captured in `view_releases`,
        outside the checkout."""
        pulses = (PULSE, local_operations.LOCAL_PULSE) if self.local else (PULSE,)
        folder = self._config_data.get('view_releases')
        publisher = 'local-' + config['resourceId']
        if self.local:
            self.local.agent_id = publisher
        if not folder:
            return {'pulses': pulses}
        from phemacast.network.service import endpoint
        from phemacast.core import phema_picture
        from .release import NAME, PHEMA_REVISION, READER, VIEW, phema
        origin = endpoint(config)['url'].rstrip('/')
        views = {}
        # Each with the picture of what it shows, which the Terminal's Phema chooser draws before it is opened.
        # RSS Viewer has none yet: its picture waits for the owner's permission review (Alvin, 2026-12-09).
        phemas = {VIEW_ID: {'name': NAME, 'revision': PHEMA_REVISION, 'phema': phema(publisher)}}
        releases = [VIEW, READER]
        if self.local:
            from . import monitor_release
            releases.append(monitor_release.MONITOR)
            phemas[MONITOR_VIEW_ID] = {'name': monitor_release.TITLE, 'revision': monitor_release.PHEMA_REVISION,
                                       'phema': monitor_release.phema(publisher),
                                       'picture': phema_picture.beside(__file__, MONITOR_VIEW_ID)}
        for release in releases:
            directory, manifest = release.capture(publisher, origin, Path(folder), dependencies=None)
            release.advertise(self.agent_card, manifest)
            views[manifest['release']] = directory
        return {'pulses': pulses, 'views': views, 'phemas': phemas}

    def start_reader(self):
        """Read the subscribed feeds in the background while this Local RSS runs."""
        if self.local:
            self.local.start()
