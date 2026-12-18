"""Registered-peer transport: narrowed directory searches and calls through Pipeline, independent of clients.

Applications supply targets, schemas, time budgets and onward declarations. This
module knows nothing about application operations, providers, keys or UI state.
Direct scoped calls (`pulse`, `events`, `call_headers` and the lookups they need) are
`prompits.core.scoped_peer_calls.ScopedPeerCalls`, which no open package ships.
"""
import asyncio
import hashlib
import json
import time
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import HTTPException
from . import directory_search
from .call_grants import CURRENT


def unwrap(value):
    for _ in range(5):
        if isinstance(value,dict) and value.get('status') in ('ok','success') and isinstance(value.get('result'),dict):value=value['result']
        else:break
    return value


_GRANTS={}
GRANT_REJECTED='Call grant rejected.'
# Plaza grants a call only to an agent signed in to it (its own token in X-Agent-Token). An agent that has lost Plaza
# (Plaza restarted, or its token lapsed) says so, instead of sending a blank `Bearer ` header httpx refuses (walk of
# 2026-12-08, during a Plaza restart).
NOT_ON_PLAZA='This agent is not connected to Plaza right now. It reconnects by itself; try again in a moment.'


def _pass_refused(error):
    """The Pipeline node refused the kept pass (pipeline_client: revoked, expired, or not this callee's): Plaza may
    have withdrawn the grant. A node that can't be reached is not a refusal."""
    return isinstance(error,httpx.ConnectError) and str(error).startswith('Pipeline refused the call')


async def _grant_rejected(response):
    """The callee's grant check refused the kept grant (connection_grants.py): the call did not run."""
    if response.status_code not in (401,403):return False
    try:value=json.loads(await response.aread() or b'{}')
    except ValueError:return False
    return isinstance(value,dict) and value.get('detail')==GRANT_REJECTED


def pipeline_route(agent):
    """The Pipeline endpoint to call an agent through: only for an agent that takes no inbound connections."""
    card=agent.get('card') or {};meta=agent.get('meta') or card.get('meta') or {}
    if card.get('accepts_inbound_from_plaza') is not False and meta.get('accepts_inbound_from_plaza') is not False:return None
    return next((e for e in meta.get('endpoints') or () if isinstance(e,dict) and e.get('kind')=='pipeline' and e.get('node')),None)


class ScopedPeerTransport:
    def __init__(self,plaza,registration,client):
        self.plaza=plaza.rstrip('/');self.registration=registration;self.client=client
        # Compatibility only, for phemacast/agent_view/http_aliases.py. Nothing reads it; it never
        # authorizes a peer (Plaza's current decision does, in ScopedPeerCalls' trusted_agents() and call_headers()).
        self.trusted_origins=set()
        self.cache={};self.limit=asyncio.Semaphore(8)

    def _viewer(self,token=''):
        if token.startswith('pc-call-'):
            parent=CURRENT.get()
            if not parent or parent.get('token')!=token:raise HTTPException(403,'Discovery requires the verified current call context.')
            token=self.registration._token or ''
        return token or self.registration._token or ''

    @staticmethod
    def search_params(view='default',**narrowing):
        """Query for one narrowed directory search; refused here, before Plaza, when nothing narrows it.

        Plaza never lists every agent (AGENTS.md, Plaza directory search)."""
        ids=narrowing.pop('id',None)
        ids=[ids] if isinstance(ids,str) else list(ids or [])
        unknown=set(narrowing)-set(directory_search.NARROWING)-set(directory_search.FLAGS)
        if unknown:raise ValueError(f'Unknown directory search parameter: {sorted(unknown)[0]}.')
        params=directory_search.params(ids=list(dict.fromkeys(str(i).strip() for i in ids if str(i or '').strip())),view=view,**narrowing)
        if len([name for name,_ in params if name=='id'])>directory_search.LIMIT:
            raise ValueError(f'Look up at most {directory_search.LIMIT} agents by id at once.')
        if not any(name in directory_search.NARROWING for name,_ in params):
            raise ValueError('Name at least one of id, q, pit_type, pulse, owner, trusted or address; Plaza never lists every agent.')
        return params

    async def search(self,token='',view='default',**narrowing):
        """One narrowed Plaza directory search: at most 50 agents, each in the named view."""
        token=self._viewer(token);params=self.search_params(view,**narrowing)
        response=await self.client.get(self.plaza+directory_search.PATH,headers={'Authorization':'Bearer '+token} if token else {},
                                       params=params,timeout=httpx.Timeout(20,connect=5),follow_redirects=False)
        response.raise_for_status()
        return response.json()

    async def pipeline_pulse(self,agent,name,parameters,token,*,timeout,practice='get_pulse_data',billing=None):
        """A pulse to an agent that takes no inbound connections, through its Pipeline node (pipeline_client.py).

        `practice` is the agent's practice (get_pulse_data, or quote_pulse_data for a price); `billing` is passed on as
        is, for a payment scope the callee checks with Plaza itself."""
        if not isinstance(practice,str) or practice not in ('get_pulse_data','quote_pulse_data'):
            raise HTTPException(403,'Only pulse practices go through Pipeline.')
        from .pipeline_agent import caller_identity
        from .pipeline_client import pipeline_client
        if CURRENT.get() is not None:
            # Answering a call: onward delegation through Pipeline comes later. The agent's own calls use as_self().
            raise HTTPException(403,'Onward calls through Pipeline are not supported yet; use as_self() for the agent\'s own calls.')
        key=caller_identity()
        payload={'sender':self.registration.agent_id,'receiver':agent['id'],'msg_type':'get_pulse_data',
            'content':{'pulse_name':name,'params':parameters},'caller_agent_name':getattr(self.registration,'agent_name',None),
            'caller_agent_address':{'pit_id':self.registration.agent_id,'plazas':[]},
            'caller_agent_url':getattr(self.registration,'public_url',None),'caller_protocol_version':'1.0','billing':billing}
        # A kept grant the node or the callee refuses (Plaza revoked it) is dropped and Plaza asked once more, so its
        # reason ("blocked", "waiting") shows at once. The refused call never reached the agent, so nothing runs twice.
        for again in (False,True):
            granted=await self._connection_grant(agent['id'],[name],token,key,fresh=again)
            endpoint={'kind':'pipeline','node':granted['node']['id'],'url':granted['node']['url']}
            async with self.limit:
                try:
                    async with pipeline_client(endpoint=endpoint,grant=granted['grant'],pass_ticket=granted['pass'],caller_key=key,timeout=timeout) as client:
                        response=await client.post('/use_practice/'+practice,json=payload)
                except httpx.ConnectError as exc:
                    if again or not _pass_refused(exc):raise
                    continue
                if not again and await _grant_rejected(response):continue
                response.raise_for_status();return unwrap(response.json())

    @asynccontextmanager
    async def pipeline_stream(self,agent,operations,method,path,*,json_body=None,token='',timeout=40.0,**device_key):
        """One request to an agent that takes no inbound connections, through its Pipeline node, under Plaza's
        connection grant for exactly `operations` (for a /use_practice/ path, the pulse name its body names). Yields the
        answer as it streams; the caller reads it inside the block. This copy has no device keys: a stream
        asked to use one is refused before anything is sent."""
        if not pipeline_route(agent):raise HTTPException(409,'That agent is not reachable through Pipeline.')
        if not isinstance(method,str) or method not in ('GET','POST') or not isinstance(path,str) or not path.startswith('/'):
            raise HTTPException(422,'A Pipeline request needs a method and a path.')
        if CURRENT.get() is not None:
            # Answering a call: onward delegation through Pipeline comes later. The agent's own calls use as_self().
            raise HTTPException(403,'Onward calls through Pipeline are not supported yet; use as_self() for the agent\'s own calls.')
        if any(value() if callable(value) else value for value in device_key.values()):
            raise httpx.ConnectError("This computer can't use a device key; it needs a newer app.")
        from .pipeline_agent import caller_identity
        from .pipeline_client import pipeline_client
        key=caller_identity()
        # As pipeline_pulse: a kept grant refused before any answer is dropped and Plaza asked once more. A stream that
        # has its answer is never sent again.
        for again in (False,True):
            granted=await self._connection_grant(agent['id'],list(operations),token,key,fresh=again)
            endpoint={'kind':'pipeline','node':granted['node']['id'],'url':granted['node']['url']}
            # Not under self.limit: a stream may stay open for long, and the callee limits its callers itself.
            async with AsyncExitStack() as stack:
                try:
                    client=await stack.enter_async_context(pipeline_client(endpoint=endpoint,grant=granted['grant'],pass_ticket=granted['pass'],
                                                                           caller_key=key,timeout=timeout))
                    response=await stack.enter_async_context(client.stream(method,path,**({'json':json_body} if json_body is not None else {})))
                except httpx.ConnectError as exc:
                    if again or not _pass_refused(exc):raise
                    continue
                if not again and await _grant_rejected(response):continue
                yield response
                return

    async def _connection_grant(self,audience,operations,token,key,*,fresh=False):
        """Plaza's connection grant for these operations on `audience`, reused until 30 s before it expires; `fresh`
        drops the kept one first (the node or the callee refused it) and asks Plaza again."""
        from .pipeline_agent import key_record
        agent_token=self.registration._token or ''
        record=key_record(key)
        cache=(self.plaza,self.registration.agent_id,audience,tuple(operations),hashlib.sha256((token or '').encode()).hexdigest(),record['keyId'])
        if fresh:_GRANTS.pop(cache,None)
        kept=_GRANTS.get(cache)
        if kept and kept['expiresAt']-time.time()>30:return kept
        if not agent_token:raise HTTPException(503,NOT_ON_PLAZA)
        response=await self.client.post(self.plaza+'/api/connection-grants',
            headers={'Authorization':'Bearer '+(token or agent_token),'X-Agent-Token':agent_token},
            # formats: this caller reads version 1 grants only.
            json={'audience':audience,'operations':list(operations),'callerKey':record['publicKey'],'formats':[1]},
                  timeout=10,follow_redirects=False)
        if response.status_code in (403,409,422):
            try:detail=response.json().get('detail')
            except ValueError:detail=None
            raise HTTPException(response.status_code,detail or 'Plaza refused a connection grant.')
        response.raise_for_status();value=response.json()
        node=value.get('node') if isinstance(value,dict) else None
        if not isinstance(node,dict) or not node.get('id') or not node.get('url') or not isinstance(value.get('grant'),dict) or not isinstance(value.get('pass'),dict):
            raise HTTPException(502,'Plaza answered a connection grant without a Pipeline node.')
        if len(_GRANTS)>=1024:_GRANTS.clear()
        _GRANTS[cache]=value
        return value
