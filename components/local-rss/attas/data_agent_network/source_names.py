"""The name people see for a data source agent.

A source keeps its configured name (FinMindDataSource) as its own and as its card's `name`: Plaza registers, checks and
addresses it by that name. Its card also carries `display_name`, that name without the class suffix (FinMind), which
the places people read show instead, as Alvin asked on 2026-11-26: "the display name of all data sources should remove
the DataSource from its class name". A separate field, not a changed `name`, was his choice on 2026-12-02, so Plaza's
already-running check and its name maps keep working.
"""
import re

SUFFIX = re.compile(r'\s*Data\s*Source$')


def display_name(name):
    """FinMindDataSource → FinMind, TWSEDataSource → TWSE; a name without the suffix, or only the suffix, stays."""
    text = str(name or '').strip()
    return SUFFIX.sub('', text).strip() or text
