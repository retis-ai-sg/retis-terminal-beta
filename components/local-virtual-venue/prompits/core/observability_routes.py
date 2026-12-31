"""An agent's own observability: the request numbers it keeps and the diagnostic logs its owner reads. Plaza's
monitoring API, which reads every agent's reports, is `plaza_observability` and is Plaza's only."""
import collections
import math
import threading
import time

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool


ROUTE_LIMIT = 50
ROUTE_SAMPLES = 256


class RouteStats:
    """Each route's request count, server errors and 90th-percentile time, kept as the agent's own numbers.

    Routes are counted by their pattern (`/agents/{agent_id}/jobs`), never by the address a caller typed, so the
    numbers stay bounded: after ROUTE_LIMIT patterns, further ones count together as `(other)`. The percentile is
    over each route's last ROUTE_SAMPLES requests. Every request counts, including the routine ones agents send every
    few seconds, which leave no other record.
    """

    def __init__(self, observations):
        self.observations = observations
        self.lock = threading.Lock()
        self.samples = {}

    def record(self, method, route, status, elapsed_ms):
        key = (str(method), str(route))
        with self.lock:
            if key not in self.samples and len(self.samples) >= ROUTE_LIMIT:
                key = (key[0], '(other)')
            samples = self.samples.get(key)
            if samples is None:
                samples = self.samples[key] = collections.deque(maxlen=ROUTE_SAMPLES)
            samples.append(float(elapsed_ms))
            ordered = sorted(samples)
            p90 = ordered[max(0, math.ceil(0.9 * len(ordered)) - 1)]
        labels = {'method': key[0], 'route': key[1]}
        self.observations.metric('http_route_requests_total', 1, kind='counter', labels=labels)
        if status >= 500:
            self.observations.metric('http_route_errors_total', 1, kind='counter', labels=labels)
        self.observations.metric('http_route_p90_ms', round(p90, 1), unit='ms', labels=labels)


def install_agent_observability(agent):
    routes = agent._route_stats = RouteStats(agent.observations)

    @agent.app.middleware('http')
    async def observe_request(request: Request, call_next):
        started, status = time.monotonic(), 500
        try:
            if request.url.path.startswith(('/api/observability', '/observability')) or not agent._should_track_request_work(request):
                response = await call_next(request)
                status = response.status_code
                return response
            with agent.observations.span(request.method + ' ' + request.url.path, kind='http',
                                         traceparent=request.headers.get('traceparent')):
                response = await call_next(request)
                status = response.status_code
                if response.status_code >= 400:
                    agent.observations.metric('http_errors_total', 1, kind='counter')
                return response
        finally:
            try:
                route = getattr(request.scope.get('route'), 'path', None) or '(unmatched)'
                routes.record(request.method, route, status, (time.monotonic() - started) * 1000)
            except Exception:
                pass  # monitoring never fails a request

    @agent.app.get('/api/agent/diagnostics/logs')
    async def owner_logs(request: Request):
        await agent._authorize_shared_agent_settings_write(request)
        return JSONResponse(await run_in_threadpool(agent.observations.store.logs, log_query(dict(request.query_params))),
                            headers={'Cache-Control': 'no-store'})

    @agent.app.on_event('shutdown')
    def release_log_handler():
        from prompits.agents.base import logger
        logger.removeHandler(agent._observation_log_handler)
        agent._observation_log_handler.close()


def log_query(value):
    result = {}
    for key in ('after', 'before', 'since', 'until', 'limit'):
        if value.get(key) not in (None, ''):
            try:
                result[key] = float(value[key]) if key in ('since', 'until') else int(value[key])
            except (ValueError, TypeError, OverflowError):
                raise HTTPException(422, 'Invalid log query.') from None
            if not math.isfinite(result[key]) or result[key] < 0 or result[key] > 10**15:
                raise HTTPException(422, 'Invalid log query.')
    result['limit'] = max(1, min(result.get('limit', 100), 500))
    for key in ('job_id', 'trace_id', 'span_id', 'level'):
        if value.get(key):
            result[key] = str(value[key])[:100]
    if result.get('level') and result['level'] not in ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'):
        raise HTTPException(422, 'Invalid log severity.')
    return result
