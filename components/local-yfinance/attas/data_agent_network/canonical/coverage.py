"""Explicit financial adapter coverage owned by the Data Sources.

Each source's module declares its own (canonical/sources/<source>.py ADAPTERS), including explicit provider-unspecified
values where the public contract does not state a unit. A package carries only its own source's.
"""
from functools import lru_cache

from .research_sources import operation_fields, operations, research_operations
from .sources import SOURCES, load

SCHEMAS={'quotes':'market.quotes.v1','history':'market.history.v1','profile':'company.profile.v1','metrics':'company.peers.v1','financials':'company.financials.v1','news':'research.news.v1','event':'company.earnings.v1','estimates':'company.estimates.v1'}


@lru_cache(maxsize=None)
def adapters(source):
    """{operation: {schema: the fields it gives}} for one source; empty for a source with no canonical code."""
    module = load(SOURCES, source)
    covered = {operation: {schema: set(fields) for schema, fields in schemas.items()}
               for operation, schemas in module.ADAPTERS.items()} if module else {}
    # A model may read several exchange tables; each operation covers the fields its own table gives.
    for schema in research_operations(source):
        for operation in operations(source, schema):
            fields = set(operation_fields(source, schema, operation))
            # A table that adds rows but no fields of its own (TWSE's and TPEx's declared dividends) is not listed for the
            # model: it can't answer it alone.
            if not fields: continue
            models = covered.setdefault('/data' if source == 'finmind' else operation, {})
            models[schema] = models.get(schema, set()) | fields
    return covered
