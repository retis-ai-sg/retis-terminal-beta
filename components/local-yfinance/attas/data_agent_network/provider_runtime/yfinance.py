"""Yahoo live quotes via yfinance, exposed by the existing source over SSE.

The Data Consultant's plan says how a message becomes a row (phemacast/data_source/planned_streams.py). Sequence numbers
count adapter events, not exchange ticks; Yahoo offers no replay or completeness guarantee.

Local yfinance streams them to the Terminal on its own computer (local_resources.py). A site's stream route, behind a
Plaza sign-in, and the source class that serves it are provider_runtime/yfinance_hosted.py's.
"""
import asyncio
import uuid
import json
import re
import ssl

from phemacast.data_source.planned_streams import PlannedStream

from fastapi import HTTPException

SCHEMA = 'market.quotes.v1'
PATH = '/api/streams/yfinance/quotes'
# What the rows are, on every event: Yahoo does not say how late a market's prices are, and Taiwan's come some 20 minutes
# late, so this source never says live. A reader takes `data: live` as live and anything else as delayed.
DATA_MODE = 'delayed'
FIELDS = ['ticker', 'last', 'changePercent', 'volume', 'observedAt', 'currency']
CAPABILITY = {'path': PATH, 'schemas': [SCHEMA], 'cost': 0, 'currency': 'plaza_point',
              'transport': 'sse', 'fields': FIELDS, 'replay': False,
              'license': 'Yahoo Finance personal use', 'maxSymbols': 100}
ROW_SCHEMA = {'type': 'object', 'properties': {
    key: {'type': ['number', 'null'] if key in ('last', 'changePercent', 'volume') else ['string', 'null']}
    for key in FIELDS}}
SPEC = {'endpoint_id': 'yfinance.live.quotes', 'operation': 'yfinance.live.quotes',
        'name': 'Yahoo live price stream', 'description': 'Continuous Yahoo price messages via yfinance. No tick replay; missing fields remain unknown.',
        'semantic_schema_id': SCHEMA, 'response_schema': {'type': 'array', 'items': ROW_SCHEMA},
        'mode': 'stream', 'transport': 'sse', 'executable': True,
        'authentication': {'required': False, 'plaza_login_required': True},
        'cost': {'amount': 0, 'currency': 'plaza_point', 'unit': 'subscription'},
        'license': CAPABILITY['license'], 'input_schema': {'type': 'object', 'additionalProperties': False},
        'documentation_url': 'https://ranaroussi.github.io/yfinance/reference/api/yfinance.AsyncWebSocket.html'}


def symbols(value):
    values = value.split(',') if isinstance(value, str) else value
    if not isinstance(values, list) or not 1 <= len(values) <= 100:
        raise HTTPException(422, 'Subscribe to between 1 and 100 Yahoo tickers.')
    if any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9^][A-Za-z0-9.^=_-]{0,39}', v) for v in values):
        raise HTTPException(422, 'Invalid Yahoo ticker.')
    return sorted(set(v.upper() for v in values))


# Yahoo's live messages name no currency for a US listing, only its exchange (seen 2026-12-30: NVDA and AAPL, NMS). Each of
# these, as Yahoo names them, quotes in US dollars only: Nasdaq's three tiers, NYSE, NYSE American, NYSE Arca, Cboe BZX and
# the OTC tiers. A message that names a currency keeps it, and any other exchange's stays unknown.
US_DOLLAR_EXCHANGES = frozenset(('NMS', 'NGM', 'NCM', 'NYQ', 'ASE', 'PCX', 'BTS', 'PNK', 'OQB', 'OQX', 'OEM', 'OGM'))


def with_currency(message):
    if message.get('currency') or message.get('exchange') not in US_DOLLAR_EXCHANGES:
        return message
    return {**message, 'currency': 'USD'}


async def yahoo_events(tickers, sequence=None, factory=None, *, models):
    if factory is None:
        import certifi
        from yfinance import AsyncWebSocket
        from websockets.asyncio.client import connect
        class VerifiedWebSocket(AsyncWebSocket):
            async def _connect(self):
                if self._ws is None:
                    self._ws = await connect(self.url, ssl=ssl.create_default_context(cafile=certifi.where()), max_size=500_000, open_timeout=15)  # tls: third-party (Yahoo Finance)
            async def close(self):
                await super().close()
                if self._heartbeat_task:
                    await asyncio.gather(self._heartbeat_task, return_exceptions=True)
        factory = VerifiedWebSocket
    tickers = symbols(tickers)
    rows = {ticker: {'ticker': ticker, **{key: None for key in FIELDS if key != 'ticker'}} for ticker in tickers}
    count = sequence or 0
    stream_id = uuid.uuid4().hex
    live = await asyncio.to_thread(PlannedStream, models, SCHEMA, tickers)
    async with factory(verbose=False) as socket:
        await socket.subscribe(tickers)
        # yfinance 1.2 listen() reuses a closed socket on reconnect. Read the
        # subscribed transport here so EOF/errors unwind and StreamHub creates
        # a fresh client. The library still owns subscription/protobuf decoding.
        count += 1
        yield live.event({'sequence': count, 'rows': list(rows.values()), 'status': 'waiting', 'data': DATA_MODE, 'snapshot': True}, stream_id)
        async for raw in socket._ws:
            if len(raw) > 500_000:
                raise ValueError('Oversized Yahoo message.')
            envelope = json.loads(raw)
            message = socket._decode_message(envelope.get('message', ''))
            if not isinstance(message, dict) or message.get('id') not in rows:
                continue
            row = live.row(message['id'], with_currency(message))
            if row is None:
                continue
            row = {**row, 'marketHours': message.get('market_hours')}
            previous = rows[row['ticker']]
            if previous.get('observedAt') and row.get('observedAt') and row['observedAt'] < previous['observedAt']:
                continue
            rows[row['ticker']] = row
            count += 1
            yield live.event({'sequence': count, 'rows': list(rows.values()), 'status': 'live', 'data': DATA_MODE, 'snapshot': True}, stream_id)
