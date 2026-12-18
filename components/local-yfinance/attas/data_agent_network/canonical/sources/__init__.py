"""Each source's own canonical code: the operations its models read, the fields each gives, what it asks its vendor, and
how its answers become model rows. service.py and research_sources.py run what every source shares and call the module
of the source they run.

A site carries every source's module. A package for the owner's computer carries only its own source's, which that source
imports. So this file only names the modules, and load() imports one when its source is asked for.

canonical/versions.py fingerprints each module into its own source's mapping version only, so a change here moves only
that source's mappings. This file only names each source's module; tests/test_mapping_fingerprint.py checks each source
names its own, and versions.py reads SOURCES and RESEARCH to know which shared code a source runs.
"""
from importlib import import_module

# {source: its module}: the sources whose models service.py plans (model_plan) and converts (converted_rows).
SOURCES = {'alpha_vantage': 'alpha_vantage', 'fugle': 'fugle', 'rss': 'rss', 'yfinance': 'yfinance'}
# The sources whose research models research_sources.py runs (execute), in the order they are declared.
RESEARCH = {'twse': 'taiwan_exchanges', 'tpex': 'taiwan_exchanges', 'finmind': 'finmind', 'yfinance': 'yfinance'}


def load(names, source):
    """The module SOURCES or RESEARCH names for a source, or None when it names none."""
    return import_module('.' + names[source], __name__) if source in names else None
