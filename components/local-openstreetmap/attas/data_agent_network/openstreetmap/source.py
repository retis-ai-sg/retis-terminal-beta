"""OpenStreetMap as a Data Source, on the shared provider runtime: the source Local OpenStreetMap runs.

`CuratedDataSource` is the profile every open-data vendor has: its card is written from the vendor's curated
definition, so nothing is read from the vendor's documentation. open_data/source.py builds the other vendors on it,
with what a site adds (Plaza registration, building the catalogs); no package for a user's computer ships that.
"""
from __future__ import annotations

import copy
import dataclasses
from typing import Any, Mapping
from phemacast.data_source.endpoint_specs import EndpointExecutionResult

from ..scaffold.provider_access import PROVIDER_EXECUTION_POLICIES
from ..scaffold.source_base import FinancialProviderDataSource
from .definition import DEFINITION, POLICY

SYMBOLOGY = {'contract_version': 'source-symbology/1', 'status': 'not_applicable', 'input_types': [], 'output_types': [],
             'notes': 'Uses country, region, area and dataset parameters; no instrument symbology.', 'evidence': []}


PROVIDER_EXECUTION_POLICIES.setdefault('openstreetmap', copy.deepcopy(POLICY))


class CuratedDataSource(FinancialProviderDataSource):
    """A public API described by its curated definition."""

    VENDOR_ID = ''
    DEFINITION: Mapping[str, Any] = {}

    def _definition(self) -> Mapping[str, Any]:
        return self.DEFINITION

    def source_profile(self) -> Mapping[str, Any]:
        definition = self._definition()
        configured = self._config_data.get('source_profile') if isinstance(self._config_data.get('source_profile'), Mapping) else {}
        keyed = bool(definition.get('authentication_required'))
        profile = {
            'source_id': self.VENDOR_ID, 'source_name': definition['source_name'], 'provider': definition['provider'],
            'description': definition['description'],
            # The credit the vendor asks for wherever its data is shown, such as under a map.
            **({'attribution': definition['attribution']} if definition.get('attribution') else {}),
            # The terms the data comes under, so a view can show them with the credit (licence check, 2026-11-15).
            **({'license': definition['license']} if definition.get('license') else {}),
            # What people should know about the key, such as the vendor plan it must come from; the Terminal shows it
            # under the key field in its Data sources.
            **({'key_note': definition['key_note']} if definition.get('key_note') else {}),
            # The description, licence and key note in other languages, by language tag; licence names stay as published.
            **({'translations': copy.deepcopy(definition['translations'])} if definition.get('translations') else {}),
            # A credit for each endpoint where its maps ask different ones (endpoint id -> credit).
            **({'attributions': dict(definition['attributions'])} if definition.get('attributions') else {}),
            'symbology': {**copy.deepcopy(SYMBOLOGY), 'evidence': [f'attas/data_agent_network/catalogs/{self.VENDOR_ID}/manifest.json']},
            'connectivity': {'status': 'configured', 'transport': 'https', 'pulse_name': 'data_availability',
                             'authentication': definition['authentication'],
                             'configuration_required': [definition['provider'] + ' API key in your Terminal'] if keyed else [],
                             'notes': ['Endpoints are curated from the provider documentation: ' + definition['documentation']]},
            'coverage': {'asset_classes': list(definition.get('coverage') or [])},
            'entitlement': {'status': 'provider-terms', 'allowed_output_forms': ['request-scoped provider response'],
                            'notes': ['Licence: ' + definition['license']]},
        }
        return {**profile, **copy.deepcopy(dict(configured)),
                'symbology': copy.deepcopy(dict(configured.get('symbology') or profile['symbology']))}


def tile_problem(parameters, deepest):
    """Why a z/x/y tile address names no tile (deeper than the map goes, or off its grid), or '' when it is one. Such a
    tile is refused here, without asking the server for it."""
    try:
        zoom, column, row = (int(parameters[name]) for name in ('TileMatrix', 'TileCol', 'TileRow'))
    except (KeyError, TypeError, ValueError):
        return ''  # left to the executor's own parameter checks
    if zoom < 0 or zoom > deepest:
        return f'This map has tiles from zoom 0 to {deepest}.'
    if not (0 <= column < 2 ** zoom and 0 <= row < 2 ** zoom):
        return f'Zoom {zoom} has no tile at column {column}, row {row}.'
    return ''


class OpenStreetMapDataSource(CuratedDataSource):
    """OpenStreetMap's standard map and OpenTopoMap as tiles, with no key.

    Their tile servers are donated and ask for light use (OpenStreetMap's Tile Usage Policy), so this source runs on
    users' own computers (scripts/run_local_openstreetmap.py), never on a shared site. Given `tile_cache`
    ({'directory', optional 'max_bytes' and 'per_minute'}), it keeps the tiles it fetched in that folder and asks the
    servers as the policy says (tile_cache.py); it never asks for a tile deeper than a map goes or off its grid."""
    VENDOR_ID = 'openstreetmap'
    DEFINITION = DEFINITION
    # The deepest zoom each server draws (its endpoint's description).
    DEEPEST = {'openstreetmap.standard_tile': 19, 'openstreetmap.topographic_tile': 17}
    BUSY = ('OpenStreetMap asks for light use: too many new map tiles were asked for in the last minute. '
            'Wait a moment and try again.')

    def __init__(self, config=None, **kwargs):
        super().__init__(config=config, **kwargs)
        cache = self._config_data.get('tile_cache')
        if self._http_client is None and isinstance(cache, Mapping) and cache.get('directory'):
            from .tile_cache import TileCache
            self._http_client = TileCache(cache['directory'], **{key: int(cache[key]) for key in ('max_bytes', 'per_minute')
                                                                 if cache.get(key) is not None})

    def execute_endpoint(self, endpoint, parameters, auth_context):
        problem = tile_problem(parameters or {}, self.DEEPEST.get(endpoint.endpoint_id, 19))
        if problem:
            return EndpointExecutionResult(status='failed', endpoint_id=endpoint.endpoint_id, data_schema=endpoint.response_schema,
                                           cost=endpoint.cost, error=problem)
        result = super().execute_endpoint(endpoint, parameters, auth_context)
        if result.status == 'rate_limited':
            result = dataclasses.replace(result, error=self.BUSY)
        return result
