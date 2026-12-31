"""Trader View as Local Trader serves it: the same view every Trader serves, under the local resource's view path.

Local Trader ships no Phema: there is one Trader View, the catalog's, which lists every Trader the account owns, on
Plaza and on this computer, whichever program serves it (Alvin, 2026-12-03: "Yes, only one").
"""
from ..list_view_release import release

# Where a local resource serves its view's files (phemacast/network/service.py).
VIEW = release('/local/v2/views/', 'Local Trader')
