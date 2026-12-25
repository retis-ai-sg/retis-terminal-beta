"""Attas's data sources, each vendor's in its own module.

The base every source derives from is phemacast's (`phemacast/data_source/`); `IMPLEMENTING_DATA_SOURCES.md` says how to
add one. This package holds several agents (scripts/agent_boundaries.py), so it re-exports nothing: import a class, and
name it in a config's `type`, from the module that defines it, such as `scaffold.sources.TWSEDataSource`.
"""
