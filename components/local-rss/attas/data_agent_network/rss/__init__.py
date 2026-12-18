"""RSS and Atom feeds as an Attas Data Source, with its own RSS Viewer (Local RSS: scripts/run_local_rss.py).

RSSDataSource and build_snapshot are the site copy's (source.py), which a site's config names here. They load only when
asked for, so Local RSS's package carries neither.
"""
_EXPORTS = {'RSSDataSource': '.source', 'build_snapshot': '.source'}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    from importlib import import_module
    return getattr(import_module(_EXPORTS[name], __name__), name)
