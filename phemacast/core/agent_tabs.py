"""Tabs that follow the agent a page names: one tab for each view that agent offers.

A Phema declares, in its composition's `phemacast:agent-tabs` extension, which of its panels sits in the first tab and
which page parameter names the agent. A host that supports it adds a tab beside that panel for each view the named
agent advertises on its card and describes as a tab (its manifest's `phemacast:agent-tab` extension). Each tab is a
one-panel Phema built here from that description and opened as its own instance, so the host's usual permission review,
reference checks and trust decisions apply to it unchanged. Its references call only the agent the page names, never
an agent the manifest names, and cost nothing. A host without this support shows the declared panel as it is.

Generic: it names no application view.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re

from prompits.core.capabilities import digest

DECLARATION = 'phemacast:agent-tabs'
DESCRIPTION = 'phemacast:agent-tab'
BINDINGS = 'phemacast:composition-references'
VERSION = '1.0.0'
MAX_TABS = 12  # the declared panel's tab and at most 11 agent views
MAX_EXCLUDED = 16
MAX_REFERENCES = 8
MAX_PARAMETERS = 16
MAX_TIMEOUT = 120
EFFECTS = ('read', 'action')
CLASSIFICATIONS = ('public', 'private')
VIEW_ID = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]{0,127}$')
NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
PULSE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]{0,127}$')
LAYOUT_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$')
HASH = re.compile(r'^[a-f0-9]{64}$')
PARAMETER_TYPES = ('string', 'number', 'integer', 'boolean')


def _exact(value, required, optional=(), what='value'):
    if not isinstance(value, dict):
        raise ValueError(f'The {what} must be an object.')
    keys = set(value)
    if not set(required) <= keys or keys - set(required) - set(optional):
        raise ValueError(f'The {what} has unexpected or missing fields.')
    return value


def _title(value, what):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80 or any(ord(c) < 32 for c in value):
        raise ValueError(f'The {what} must be a short plain text.')
    return value


def declaration(phema):
    """The page's agent tabs, checked: `{panel, parameter, exclude}`; None when it declares none.

    `panel` is a top-level agent-view panel, which the first tab shows under its own title. `parameter` is a string
    page parameter holding the agent's id (the page sets it, such as a picker's choice). `exclude` lists the views of
    that agent that get no tab (such as the panel's own view). Raises ValueError for a malformed declaration."""
    from .composition import composition
    node = composition(phema)
    value = (node.get('extensions') or {}).get(DECLARATION)
    if value is None:
        return None
    _exact(value, ['version', 'panel', 'parameter'], ['exclude'], 'agent tabs declaration')
    if value['version'] != VERSION:
        raise ValueError('Unsupported agent tabs declaration version.')
    document = (node.get('presentation') or {}).get('document') or {}
    layout = (document.get('design') or {}).get('layout') or {}
    panel = next((child for child in layout.get('children') or [] if isinstance(child, dict) and child.get('id') == value['panel']), None)
    if not panel or panel.get('tabId') or (panel.get('renderer') or {}).get('id') != 'phemacast:agent-view':
        raise ValueError('Agent tabs follow a top-level agent-view panel of the page.')
    if layout.get('tabbedView'):
        raise ValueError('A page with layout tabs cannot also follow an agent with tabs.')
    declared = ((document.get('design') or {}).get('params') or {}).get(value['parameter'])
    if not isinstance(declared, dict) or declared.get('type') != 'string':
        raise ValueError('Agent tabs follow a string page parameter.')
    exclude = value.get('exclude', [])
    if not isinstance(exclude, list) or len(exclude) > MAX_EXCLUDED or any(not isinstance(v, str) or not VIEW_ID.fullmatch(v) for v in exclude):
        raise ValueError('Exclude at most 16 views by their id.')
    return {'panel': value['panel'], 'parameter': value['parameter'], 'exclude': sorted(set(exclude))}


def description(manifest):
    """A view manifest's description of itself as a tab, checked; None when it has none.

    `{title, titles, references, parameters}`: its title in English and in every language the container names AI action
    titles in; each composition reference it calls (its pulse, input schema, timeout, effect and data classification),
    which must be exactly the manifest's declared bindings with matching schema digests; and the page values the view
    keeps (optional). Raises ValueError for a malformed description."""
    from phemacast.agent_view.contracts import AI_TITLE_LANGUAGES
    extensions = manifest.get('extensions') or {}
    value = extensions.get(DESCRIPTION)
    if value is None:
        return None
    _exact(value, ['version', 'title', 'titles', 'references'], ['parameters'], 'agent tab description')
    if value['version'] != VERSION:
        raise ValueError('Unsupported agent tab description version.')
    _title(value['title'], 'tab title')
    titles = value['titles']
    if not isinstance(titles, dict) or set(titles) != set(AI_TITLE_LANGUAGES):
        raise ValueError('Give the tab title in every language: ' + ', '.join(AI_TITLE_LANGUAGES) + '.')
    for language, text in titles.items():
        _title(text, f'tab title in {language}')
    declared = extensions.get(BINDINGS) or {}
    bindings = {row.get('id'): row.get('schemaDigest') for row in declared.get('bindings') or [] if isinstance(row, dict)}
    if declared.get('version') != '1.0.0' or not bindings:
        raise ValueError('A tab view declares its composition references.')
    references = value['references']
    if not isinstance(references, list) or not 1 <= len(references) <= MAX_REFERENCES:
        raise ValueError(f'Describe 1 to {MAX_REFERENCES} references.')
    seen = set()
    for row in references:
        _exact(row, ['id', 'pulse', 'inputSchema', 'timeoutSeconds', 'effect', 'classification'], (), 'tab reference')
        if row['id'] in seen or row['id'] not in bindings:
            raise ValueError('Each described reference is one declared binding, once.')
        seen.add(row['id'])
        if not isinstance(row['pulse'], str) or not PULSE.fullmatch(row['pulse']):
            raise ValueError('Name the pulse a reference calls.')
        if not isinstance(row['inputSchema'], dict) or len(json.dumps(row['inputSchema'])) > 64_000:
            raise ValueError('A reference needs a bounded input schema.')
        if not HASH.fullmatch(str(bindings[row['id']])) or digest(row['inputSchema']) != bindings[row['id']]:
            raise ValueError('A described input schema differs from its declared binding.')
        if type(row['timeoutSeconds']) is not int or not 1 <= row['timeoutSeconds'] <= MAX_TIMEOUT:
            raise ValueError(f'A reference waits 1 to {MAX_TIMEOUT} seconds.')
        if row['effect'] not in EFFECTS or row['classification'] not in CLASSIFICATIONS:
            raise ValueError('A tab reference reads or acts, on public or private data.')
    if seen != set(bindings):
        raise ValueError('Describe every declared binding.')
    parameters = value.get('parameters', {})
    if not isinstance(parameters, dict) or len(parameters) > MAX_PARAMETERS:
        raise ValueError(f'Keep at most {MAX_PARAMETERS} page values.')
    for name, schema in parameters.items():
        if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(schema, dict) or schema.get('type') not in PARAMETER_TYPES \
                or len(json.dumps(schema)) > 4_000:
            raise ValueError('A kept page value is a named plain value.')
    return deepcopy(value)


def offered(manifest, declared):
    """The view's tab description when the page following its agent may show it as a tab; None otherwise.

    A tab view calls its agent only through its described composition references: no direct operations, no onward
    dependencies on other agents. A view the page excludes, or one without a description, gets no tab."""
    if not isinstance(manifest, dict) or manifest.get('viewId') in declared['exclude']:
        return None
    if manifest.get('operations') or manifest.get('dependencies'):
        return None
    return description(manifest)


def tab_id(view_id):
    return 'agent:' + view_id


def phema_id(agent_id, view_id):
    """A stable layout id for the tab Phema of this agent's view."""
    slug = re.sub(r'[^A-Za-z0-9_-]', '-', view_id)[:50].strip('-') or 'view'
    return 'agent-tab-' + slug + '-' + digest([agent_id, view_id])[:12]


def tab(view_id, described):
    """What a host lists for one tab: its id and title in each language."""
    return {'id': tab_id(view_id), 'viewId': view_id, 'title': described['title'], 'titles': deepcopy(described['titles'])}


def tab_phema(agent_id, manifest, described, owner=''):
    """The one-panel Phema a tab opens: the agent's view, calling only that agent through the described references."""
    from .composition_permissions import KEY
    from .layout import GRAMMAR, from_layout
    if not isinstance(agent_id, str) or not 1 <= len(agent_id) <= 200:
        raise ValueError('A tab follows one agent.')
    view_id = manifest['viewId']
    identity, title = phema_id(agent_id, view_id), described['title']
    references = [{'id': row['id'], 'kind': 'pulse', 'target': {'agentId': agent_id, 'pulse': row['pulse']}, 'inputs': {},
                   'interaction': {'inputSchema': deepcopy(row['inputSchema'])}, 'refresh': {'trigger': 'manual'},
                   'maxAgeSeconds': 0, 'timeoutSeconds': row['timeoutSeconds'], 'onFailure': 'unavailable'}
                  for row in described['references']]
    bindings = [{'id': row['id'], 'schemaDigest': digest(row['inputSchema'])} for row in described['references']]
    media = {'agentId': agent_id, 'viewId': view_id, 'release': 'current', 'manifestDigest': 'current',
             'sourceMode': 'parameters', 'parameters': {}, 'extensions': {BINDINGS: {'version': '1.0.0', 'bindings': bindings}}}
    params = {name: {**deepcopy(schema), 'readOnly': True} for name, schema in described.get('parameters', {}).items()}
    document = {'id': identity, 'name': title, 'description': title,
                'extensions': {'phemacast:ui': {'version': 1, 'defaultLocale': 'en', 'messages': {title: deepcopy(described['titles'])}}},
                'design': {'schemaVersion': GRAMMAR, 'id': identity, 'title': title, 'params': params, 'dataRequirements': [],
                           'layout': {'id': 'agent-tab-layout', 'type': 'grid', 'columns': 12, 'snapToGrid': True, 'children': [{
                                          'id': 'agent-tab', 'title': title, 'renderer': {'id': 'phemacast:agent-view', 'version': '1.0.0'},
                                          'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 1}, 'media': media}]}}}
    permissions = {'version': '1', 'references': [{'id': row['id'], 'effect': row['effect'], 'classification': row['classification'],
                                                   'maxPoints': 0} for row in described['references']],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [], 'plugins': [],
                   'childAuthority': {}}
    return from_layout(document, owner=owner, references=references, capabilities=[{'id': KEY, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', KEY: permissions})
