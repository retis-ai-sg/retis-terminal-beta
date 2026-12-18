"""The programs on this computer a component may use: those its own Retis MAS Manager runs, then those no MAS Manager
started. Another MAS Manager's are left out, as a Terminal leaves them out (`binding.py`; Alvin, 2026-12-16, for the
price sources Local Alerts reads: "Only its own").

Several MAS Managers may run on one computer, each with its own components, so two programs may have one name. A MAS
Manager tells each component it starts which one it is (`RETIS_MAS_MANAGER_ID`), and each program says which runs it
(`runBy`, discovery.mas_manager_fields). A component no MAS Manager started has none of its own, so it uses only the
programs no MAS Manager started.

A program on another computer names no `runBy` here; leaving those out is the caller's own choice.
"""
import os

from .service import MAS_MANAGER_ENV

OWN, NONE, OTHER = 'own', 'none', 'other'
ORDER = (OWN, NONE)


def run_by(row):
    """Who runs this program (a discovery row or a description), as this component sees it: its own MAS Manager
    (OWN), no MAS Manager (NONE) or another one (OTHER)."""
    runner = row.get('runBy')
    return NONE if not runner else OWN if runner == os.environ.get(MAS_MANAGER_ENV) else OTHER


def own_programs(rows):
    """Those of `rows` this component may use, its own MAS Manager's first; those alike keep their order."""
    return sorted((row for row in rows if run_by(row) != OTHER), key=lambda row: ORDER.index(run_by(row)))
