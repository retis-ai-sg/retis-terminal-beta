"""OpenStreetMap's tiles as a Data Source: what it says about itself and how it is asked.

Curated from the tile servers' own documentation, as every open-data vendor is (open_data/vendors.py, which adds the
endpoints its catalog is built from; the committed catalog is catalogs/openstreetmap/).
"""
from __future__ import annotations

TILE_CLIENT = 'RetisTerminal/1.0 (+https://retis.ai)'
OSM_DOCS = 'https://operations.osmfoundation.org/policies/tiles/'
DEFINITION = {
    'source_name': 'OpenStreetMap Tiles Data Source', 'provider': 'OpenStreetMap Foundation and OpenTopoMap',
    'description': 'OpenStreetMap as map tiles: the standard street map from the OpenStreetMap Foundation\'s tile servers '
                   '(to zoom 19) and the topographic map with contours and hill shading from OpenTopoMap (to zoom 17).',
    'coverage': ['global', 'streets', 'terrain', 'map tiles'],
    'authentication': 'No key is required; the tile servers ask for light use and an identifying User-Agent.',
    'license': 'Map data © OpenStreetMap contributors (ODbL); standard tiles CC BY-SA 2.0; OpenTopoMap tiles CC BY-SA 3.0.',
    # OpenTopoMap credits its map as "© OpenStreetMap contributors, SRTM | © OpenTopoMap (CC-BY-SA)".
    'attribution': '© OpenStreetMap contributors · topographic map: © OpenTopoMap (CC-BY-SA), SRTM',
    # Each map's own credit, so a view showing only the standard map doesn't credit OpenTopoMap.
    'attributions': {'openstreetmap.standard_tile': '© OpenStreetMap contributors',
                     'openstreetmap.topographic_tile': '© OpenStreetMap contributors · topographic map: © OpenTopoMap (CC-BY-SA), SRTM'},
    # The description and licence in Traditional Chinese; licence names, credits and links stay as published.
    'translations': {'zh-TW': {'description': '以地圖圖磚呈現的 OpenStreetMap：OpenStreetMap 基金會圖磚伺服器的標準街道圖（縮放到 19），以及 OpenTopoMap 含等高線與地形陰影的地形圖（縮放到 17）。',
                               'license': '地圖資料 © OpenStreetMap contributors（ODbL）；標準街道圖圖磚 CC BY-SA 2.0；OpenTopoMap 圖磚 CC BY-SA 3.0。'}},
    'documentation': OSM_DOCS,
}
POLICY = {'base_url': 'https://tile.openstreetmap.org', 'required': False,
          'headers': {'Accept': 'image/png', 'User-Agent': TILE_CLIENT},
          'allowed_base_hosts': ('tile.openstreetmap.org', 'tile.opentopomap.org')}
