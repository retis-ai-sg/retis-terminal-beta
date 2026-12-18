"""Chart span and observation interval are separate provider request dimensions: each source's module asks its vendor for
a span (history_parameters), and the bars it answers with are kept here."""
from fastapi import HTTPException


def history_observations(rows, span):
    rows=sorted(rows,key=lambda row:str(row.get('timestamp','')))
    if span not in ('1D','1W'):return rows
    # Never present daily observations as intraday bars, even if a provider
    # ignores an interval parameter or the account lacks an intraday entitlement.
    timed=[r for r in rows if len(str(r.get('timestamp','')))>10]
    if rows and not timed:raise HTTPException(409,'Source returned daily bars; the requested intraday interval is unavailable.')
    days=sorted({str(r['timestamp'])[:10] for r in timed})[-(1 if span=='1D' else 5):]
    return [r for r in timed if str(r['timestamp'])[:10] in days]
