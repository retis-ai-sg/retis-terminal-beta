"""Each source's mapping version, and the fingerprint of the code that source runs.

A source's mappings (ai.attas.mapping.<source>.<schema>) are immutable in Plaza's registry once published, and each
names the code that answers it (execution.implementationDigest). Each source has its own version, so a change to one
source's code moves only that source's mappings (docs/plans/source-mapping-versions.md; Alvin, 2026-12-13: "Per-source
+ guard"). Until 25.0.0 one version covered every source; 27.0.0 is each source's first version of its own.

The fingerprint covers the shared code this source's requests run through (SERVICE, RESEARCH or both, as
canonical/sources names them), the code it runs beyond that (OWN) and the fields each of its operations covers. It reads
each file without its comments, blank lines, trailing spaces and runs of spaces, so a reworded comment moves nothing. It uses this module's own scanner, not Python's tokenizer, so every Python version
reads a file the same way. Model definitions are not in it: each mapping pins its model by digest (target_ref).

This file is not fingerprinted: a version belongs to the published record, not to the code. When
tests/test_mapping_fingerprint.py fails for a source, move that source's version below to its next major version and
record the new digest there; no other source moves.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

# The directory the paths below are relative to (attas/data_agent_network).
ROOT = Path(__file__).resolve().parents[1]

SOURCE_VERSIONS = {
    'alpha_vantage': '28.0.0',
    'finmind': '28.0.0',
    'fugle': '29.0.0',
    'rss': '28.0.0',
    'tpex': '29.0.0',
    'twse': '29.0.0',
    'yfinance': '29.0.0',
}

# The service plans a model request, normalizes its rows and builds the canonical result (canonical/sources SOURCES).
SERVICE = ('canonical/service.py', 'canonical/finance.py', 'canonical/earnings.py', 'canonical/history.py')
# The research executor answers the research models: exchange tables, FinMind, fund holdings and analytics
# (canonical/sources RESEARCH). service.py only routes such a request to it (execute_model), so a source that answers
# research models only leaves the service out, and a source that never answers one leaves the executor out.
RESEARCH = ('canonical/research_sources.py', 'canonical/finance.py')
# The code each source runs beyond the shared code: its module in canonical/sources/, and what that module uses.
OWN = {
    'alpha_vantage': ('canonical/sources/alpha_vantage.py',),
    'finmind': ('canonical/sources/finmind.py', 'canonical/sources/taiwan.py'),
    'fugle': ('canonical/sources/fugle.py', 'canonical/stream.py', 'provider_runtime/fugle.py'),
    'rss': ('canonical/sources/rss.py',),
    'tpex': ('canonical/sources/taiwan_exchanges.py', 'canonical/sources/taiwan.py'),
    'twse': ('canonical/sources/taiwan_exchanges.py', 'canonical/sources/taiwan.py'),
    'yfinance': ('canonical/sources/yfinance.py', 'canonical/analytics.py', 'canonical/stream.py',
                 'provider_runtime/yfinance.py'),
}


def code_text(text):
    """A Python file's code without its comments, blank lines, trailing spaces or runs of spaces outside strings."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    out, i, n, quote, line_start = [], 0, len(text), None, True
    while i < n:
        c = text[i]
        if quote:
            if c == '\\':
                out.append(text[i:i+2]); i += 2
            elif text.startswith(quote, i):
                out.append(quote); i += len(quote); quote = None
            else:
                out.append(c); i += 1
        elif c == '#':
            while i < n and text[i] != '\n':
                i += 1
        elif c in '\'"':
            quote = text[i:i+3] if text[i:i+3] in ("'''", '"""') else c
            out.append(quote); i += len(quote); line_start = False
        elif c in ' \t':
            j = i
            while j < n and text[j] in ' \t':
                j += 1
            out.append(text[i:j] if line_start else ' '); i = j
        else:
            out.append(c); i += 1; line_start = c == '\n'
    return '\n'.join(line.rstrip() for line in ''.join(out).split('\n') if line.strip())


def files(source_id):
    """Every file this source's fingerprint reads: the shared code its requests run through, then its own."""
    from .sources import SOURCES, RESEARCH as RESEARCHED
    if source_id not in OWN:
        raise ValueError('No mapping version is declared for source ' + str(source_id) + ' (canonical/versions.py).')
    shared = (SERVICE if source_id in SOURCES else ()) + (RESEARCH if source_id in RESEARCHED else ())
    return tuple(dict.fromkeys(shared + OWN[source_id]))


@lru_cache(maxsize=None)
def implementation_digest(source_id):
    """The fingerprint of the code that answers this source's mappings."""
    from .coverage import adapters
    files_read = {name: code_text((ROOT / name).read_text(encoding='utf-8')) for name in files(source_id)}
    coverage = {operation: {schema: sorted(fields) for schema, fields in schemas.items()}
                for operation, schemas in adapters(source_id).items()}
    body = json.dumps({'files': files_read, 'coverage': coverage}, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()
