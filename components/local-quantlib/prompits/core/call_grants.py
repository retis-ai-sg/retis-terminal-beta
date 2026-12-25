"""Single-use, audience/body-bound call credentials; never UI sessions."""
from contextvars import ContextVar
import hashlib
import json
import os
import math
import re
from urllib.parse import parse_qsl, urlencode
import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse


PREFIX = 'pc-call-'
CURRENT = ContextVar('scoped_call', default=None)
AUTH_FIELDS = {'caller_plaza_token','caller_user_token','caller_direct_token'}


def binding(method, path, body=None, query=''):
    if isinstance(body, dict): body = {k:v for k,v in body.items() if k not in AUTH_FIELDS}
    return hashlib.sha256(json.dumps({'method':method.upper(), 'path':path,
        'query':urlencode(sorted(parse_qsl(query, keep_blank_values=True))), 'body':body},
        sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def operation_binding(method, path, body=None, query=''):
    """The verified-operation protocol binds exact query bytes and ordering."""
    if isinstance(body, dict):body={k:v for k,v in body.items() if k not in AUTH_FIELDS}
    return hashlib.sha256(json.dumps({'method':method.upper(),'path':path,'query':query,'body':body},
        sort_keys=True,separators=(',', ':'),allow_nan=False).encode()).hexdigest()


def reported_operations(agent,path,body):
    """What this agent will run for a practice call, for Plaza to check against permission groups when it redeems the
    grant: the pulse it resolves, for an agent that dispatches by pulse, or else the practice its route names."""
    if not path.startswith('/use_practice/'): return []
    practice=path[len('/use_practice/'):].strip('/')
    hook=getattr(agent,'resolved_pulse_operations',None)
    named=hook(practice,body.get('content') if isinstance(body,dict) else None) if callable(hook) else None
    return [str(name)[:200] for name in named][:8] if named else ([practice] if practice else [])


# A message to an agent's mailbox is the operation its permission groups call 'mailbox' (BaseAgent.MAILBOX_PRACTICE_ID).
MAILBOX_PATH,MAILBOX_OPERATION='/mailbox','mailbox'


def request_operation(path,body):
    """The operation a request is, as its sender names it for a grant and its receiver when it redeems the grant."""
    if path.startswith('/use_practice/') and isinstance(body,dict):
        content=body.get('content')
        return (content.get('pulse_name') if isinstance(content,dict) else None) or path.rsplit('/',1)[-1]
    if (path.rstrip('/') or '/')==MAILBOX_PATH:return MAILBOX_OPERATION
    return path


# A Host header is a name or address and perhaps a port, nothing else.
HOST_HEADER = re.compile(r"(?:\[[0-9A-Za-z:.%_~-]+\]|[A-Za-z0-9._~-]+)?(?::[0-9]{1,5})?")


def refuse_malformed_hosts(app) -> None:
    """Refuse a request whose Host header is no host, before any middleware of `app`, whenever it is added.

    Starlette builds `request.url` from the Host header as sent, so `Host: x/ok?` makes `request.url.path` read `/ok`
    while the router serves the real path: every check of that path is then made on a path the caller chose
    (enterprise agent security, S0)."""
    build = app.build_middleware_stack

    def build_guarded():
        inner = build()

        async def guarded(scope, receive, send):
            if scope["type"] in ("http", "websocket"):
                hosts = [value for key, value in scope.get("headers") or () if key.lower() == b"host"]
                if len(hosts) > 1 or hosts and not HOST_HEADER.fullmatch(hosts[0].decode("latin-1")):
                    if scope["type"] == "websocket":
                        await send({"type": "websocket.close", "code": 1008})
                    else:
                        await JSONResponse({"detail": "The Host header is malformed."}, status_code=400,
                                           headers={"Cache-Control": "no-store"})(scope, receive, send)
                    return
            await inner(scope, receive, send)

        return guarded

    app.build_middleware_stack = build_guarded


def install_agent_call_grants(agent):
    timeout = float(os.environ.get('PROMPITS_CALL_GRANT_TIMEOUT_SECONDS', '10'))
    if not math.isfinite(timeout) or not 1 <= timeout <= 90:
        raise ValueError('Call grant timeout must be bounded between one and ninety seconds.')
    @agent.app.middleware('http')
    async def scoped(request, call_next):
        token=request.headers.get('authorization','').removeprefix('Bearer ')
        body=None
        if request.url.path.startswith('/use_practice/'):
            try: body=await request.json()
            except ValueError: pass
            if isinstance(body,dict): token=body.get('caller_plaza_token') or token
        if not str(token).startswith(PREFIX): return await call_next(request)
        # A grant is checked with the agent's Plaza. Plaza itself has none to ask: a grant sent to it is refused.
        if getattr(agent,'call_grants',None) is not None and not getattr(agent,'plaza_url',None): return JSONResponse({'detail':'Plaza takes no call grants; an agent reads it as itself.'},status_code=403)
        if body is None and request.method not in ('GET','HEAD'):
            try: body=await request.json()
            except ValueError: return JSONResponse({'detail':'Call grants require JSON.'},status_code=403)
        try:
            operations=reported_operations(agent,request.url.path,body)
            response=await agent._plaza_request_async('post','/api/call-grants/consume',
                headers=agent._ensure_token_valid(),json={'token':token,'binding':binding(request.method,request.url.path,body,request.url.query),
                    'exact_binding':operation_binding(request.method,request.url.path,body,request.url.query),'operation':request_operation(request.url.path,body),
                    'operations':operations,**({'site_admin':True} if getattr(agent,'SITE_ADMINS_ACT',False) is True else {})},
                timeout=timeout,retries=0)
            if response.status_code!=200: raise HTTPException(403,'Call grant rejected.')
            verified=response.json()
            agent_id=agent.agent_id() if callable(agent.agent_id) else agent.agent_id
            if verified['audience']!=str(agent_id): raise HTTPException(403,'Call audience mismatch.')
            request.state.scoped_call=verified
            context=CURRENT.set({**verified,'token':token,'plaza':agent.plaza_url,
                'transport':{'method':request.method,'path':request.url.path,'query':request.url.query,
                             'binding':operation_binding(request.method,request.url.path,body,request.url.query) if verified.get('authority')
                                else binding(request.method,request.url.path,body,request.url.query)}})
            try: return await call_next(request)
            finally: CURRENT.reset(context)
        except HTTPException as exc: return JSONResponse({'detail':exc.detail},status_code=exc.status_code)
        except httpx.RequestError:
            # A consume acknowledgement may be lost after Plaza has accepted
            # it. Never retry it or enter an unverified business handler.
            return JSONResponse({'detail':'Scoped authority unavailable. Check the original operation receipt before trying again.',
                                 'recoveryRequired':True,'executionReplayAllowed':False},status_code=503)


def verified_context():
    grant=CURRENT.get()
    if not grant: raise HTTPException(403,'Scoped token requires a verified request.')
    user=grant.get('user') or {}
    context={'agent_id':grant['actor'],'agent_name':grant.get('actorName'),'auth_mode':'scoped_call','plaza_url':grant.get('plaza'),
        'user_id':user.get('id'),'user_auth_mode':'scoped_call','user_role':'user','user':user,
        'email':user.get('email'),'username':user.get('username'),'delegation':grant,
        # Plaza's word, for an agent that asked, that this person is one of the site's admins now (caller_is_site_admin).
        'site_admin':grant.get('site_admin') is True}
    if grant.get('child'):
        # A child agent's call (child_agents.py): the caller is the child, vouched for by its registered parent.
        context.update(agent_id=grant['child'],agent_name=grant.get('child_name') or '',parent_agent_id=grant['actor'],
                       parent_agent_name=grant.get('actorName') or '',child=True)
    return context
