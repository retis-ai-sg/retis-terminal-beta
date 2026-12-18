"""The rows Local Alerts reads with the owner's key, shared with the other components on this computer (AGENTS.md,
Components on one computer share data; release 0.3 D22).

Local Alerts offers them as a `quotes` stream, the same stream any quote source here offers, so a component reads it
without knowing a vendor: first Local Virtual Venue, which builds its books from it. It is offered only while Local
Alerts holds a key. Each event names the source the rows came from, passes that source's terms from its card
(`data_source.terms`) and says whether its data is live, as the source declares it: a source that publishes a live
stream (`directAccess.streams`) is live. The rows carry no key.

Who may read it: only a program on this computer that is not a Terminal window (a caller the Manager forwards for a
paired device or a Plaza account, or a Terminal window signed in to an account, is refused). The rows never leave
this computer this way. The symbols asked for share the keyed stream with the alerts' own, which come first, up to
the stream's capacity; a symbol the keyed source doesn't cover gets no rows.
"""
from __future__ import annotations

import asyncio
import secrets

from fastapi import HTTPException

from .contracts import MAX_SYMBOLS, QUOTES

QUEUED = 50    # events kept for a reader that falls behind; the oldest go first


def here(caller):
    """Whether a stream's caller is a component on this computer: not forwarded by the Manager, not a Terminal window."""
    caller = caller or {}
    return caller.get('authentication') == 'this-computer' and not caller.get('account')


class SharedRows:
    def __init__(self):
        self.readers = {}       # token -> (symbols, queue)
        self.keyed = None       # the KeyedSource whose rows are shared
        self.replan = None      # async (): place the readers' symbols on the keyed stream again
        self.pending = set()    # plans started when a reader left

    def symbols(self):
        """Every symbol a reader asks for."""
        found = set()
        for symbols, _ in self.readers.values():
            found |= symbols
        return found

    def publish(self, rows):
        """Rows the keyed stream brought: each reader gets those for its symbols."""
        for symbols, queue in list(self.readers.values()):
            mine = [row for row in rows if str(row.get('ticker') or '').upper() in symbols]
            if not mine:
                continue
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(mine)

    async def _changed(self):
        if self.replan is not None:
            await self.replan()

    async def stream(self, parameters, caller):
        """The `quotes` stream: {status, rows, source, terms, data} for the symbols asked, as long as the reader stays."""
        if not here(caller):
            yield {'status': 'unavailable', 'refused': True,
                   'error': 'Local Alerts shares the rows it reads only with the other components on this computer.'}
            return
        if not isinstance(parameters, dict) or set(parameters) - {'schema', 'symbols', 'sequence'}:
            raise HTTPException(422, 'Unsupported stream parameters.')
        if parameters.get('schema') != QUOTES:
            yield {'status': 'unavailable', 'refused': True, 'error': f'Local Alerts shares only {QUOTES} rows.'}
            return
        asked = parameters.get('symbols')
        if not isinstance(asked, list) or not all(isinstance(symbol, str) and 0 < len(symbol) <= 32 for symbol in asked):
            raise HTTPException(422, 'Name the symbols to stream.')
        keyed = self.keyed
        if keyed is not None:
            await keyed.prepare()
        if keyed is None or not keyed.ready():
            reason = (keyed.report()['reason'] if keyed is not None else '') or 'Local Alerts holds no key now.'
            yield {'status': 'unavailable', 'refused': True, 'error': reason[:200]}
            return
        token, queue = secrets.token_hex(8), asyncio.Queue(QUEUED)
        self.readers[token] = (frozenset(symbol.upper() for symbol in asked[:MAX_SYMBOLS]), queue)
        try:
            await self._changed()
            origin = keyed.origin()
            yield {'status': 'waiting', 'rows': [], **origin}
            while True:
                rows = await queue.get()
                yield {'status': 'live', 'rows': rows, **keyed.origin()}
        finally:
            # A reader that leaves may be cancelled: the plan runs as its own task rather than in this one.
            self.readers.pop(token, None)
            if self.replan is not None:
                task = asyncio.get_running_loop().create_task(self._changed())
                self.pending.add(task)
                task.add_done_callback(self.pending.discard)
