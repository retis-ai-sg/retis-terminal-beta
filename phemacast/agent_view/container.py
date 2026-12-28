"""Generic container: Plaza-trusted publishers, scoped calls and a confined VM.

Manifest locations come from current Plaza registrations, never a Phema URL.
Application schemas/state remain in publishers.
"""
import asyncio,json,time,secrets
from pathlib import Path
from fastapi import HTTPException,Request
from fastapi.responses import Response,HTMLResponse
import httpx
from prompits.core.capabilities import digest
from .broker import ReceiptJournal,pointer
from .contracts import CONFINED_CAPABILITY,manifest_digest
from .host_releases import HostReleases
from .host import AgentViewHost,mount_agent_view_routes
from .grants import VerifiedOperationGrantIssuer
from .transport import LocalPublisherTransport,PinnedPublisherTransport
from .trust import trusted_interface_approval


MISSING_LOCAL='The program on this computer that shows this view is not answering.'
# A publisher nobody lists just now (release 0.3.1, H11): it is asked for once more after PUBLISHER_RETRY_SECONDS, since a
# reload found it again each time it was seen, and then the view says so in words people read (the host's word table).
MISSING_PUBLISHER='The agent that shows this view is not answering just now. Reload the view in a moment.'
PUBLISHER_RETRY_SECONDS=3
UNLISTED=MISSING_PUBLISHER
# The meta sections a view's publisher is read with: the views it advertises, and the owner its card names.
VIEW_KEYS=('phemacast_agent_views','owner_user_id')


async def current_publisher(network,token,agent_id,keys=VIEW_KEYS):
    """The publisher by its exact id, as Plaza lists it for this viewer now, with only the meta sections a view needs:
    never Plaza's whole directory (AGENTS.md, Plaza directory search). Plaza names a registered publisher's owner: the
    account it verified at registration, which the trust view carries."""
    rows=await network.directory(token,force=True,id=agent_id,keys=keys)
    peer=next((row for row in rows if row.get('id')==agent_id),None)
    if peer is None or peer.get('localId'):return peer
    return {**peer,'card':{**(peer.get('card') or {}),'owner_user_id':peer.get('_plazaOwner')}}


async def advertises(network,peer,pulse,token):
    """Whether the publisher offers `pulse` now: as its entry lists it, else Plaza's pulse view of that publisher."""
    if not isinstance(pulse,str) or not pulse:return False
    if pulse in {row.get('name') or row.get('pulse_name') for row in peer.get('meta',{}).get('supported_pulses',[])}:return True
    published=getattr(network,'published_pulse',None)
    return published is not None and await published(peer,pulse,token) is not None


async def plaza_allow_agent(network,token,agent_id,access):
    """The window's account names `access['member']`, an agent, on the lists of one resource `agent_id` keeps, in its
    Plaza, or takes it off them (`access['allow']`): such an agent may see and open the resource, never change it
    (AGENTS.md, 2026-12-21: adding a Persona to a forum). Plaza decides whether this account may change the resource's
    lists. A program on this computer keeps no Plaza resources. Answers {allowed}; Plaza's reason when it refuses."""
    if str(agent_id).startswith('local-'):raise PermissionError('A program on this computer keeps no Plaza resources.')
    try:
        response=await network.client.put(network.plaza+'/api/access/resources/agents',headers={'Authorization':'Bearer '+token},
            json={'agent_id':agent_id,'resource':access['resource'],'member':access['member'],'allow':access['allow']},timeout=15)
    except httpx.HTTPError:
        raise PermissionError("Plaza didn't answer. Look at the resource's lists in Plaza to see whether it changed.") from None
    if not response.is_success:
        try:detail=response.json().get('detail')
        except (ValueError,AttributeError):detail=None
        raise PermissionError(detail[:200] if isinstance(detail,str) and detail else "Plaza didn't change the lists.")
    # Plaza answers with the resource's named agents (docs/spec/plaza-resource-agents.md): the member is allowed while
    # it is named there and Plaza still lists it.
    try:answer=response.json()
    except ValueError:answer={}
    agents=answer.get('agents') if isinstance(answer,dict) else None
    if not isinstance(agents,list):return {'allowed':access['allow']}
    return {'allowed':any(isinstance(one,dict) and one.get('id')==access['member'] and one.get('gone') is not True
                          for one in agents)}


async def plaza_hold(network,token,agent_id,hold):
    """Points the window's account holds on its Plaza for one resource `agent_id` keeps, such as a bid, until
    `hold['until']`: Plaza gives them back then unless that agent releases or settles the hold first. A hold that names
    `payeeAgentId` pays that agent's owner when `agent_id` settles it (docs/spec/plaza-point-holds.md). A program on
    this computer keeps no Plaza points. Answers the hold's id, points, end and status; Plaza's reason when it refuses."""
    if str(agent_id).startswith('local-'):raise PermissionError('A program on this computer cannot hold points.')
    body={'request_id':hold['requestId'],'agent_id':agent_id,'resource':hold['resource'],'points':hold['points'],
        'until':hold['until']}
    if hold.get('payeeAgentId'):body['payee_agent_id']=hold['payeeAgentId']
    try:
        response=await network.client.post(network.plaza+'/api/point-holds',headers={'Authorization':'Bearer '+token},
            json=body,timeout=15)
    except httpx.HTTPError:
        raise PermissionError("Plaza didn't answer. If it held the points, they come back to you by the time shown.") from None
    if not response.is_success:
        try:detail=response.json().get('detail')
        except (ValueError,AttributeError):detail=None
        raise PermissionError(detail[:200] if isinstance(detail,str) and detail else 'Plaza did not hold the points.')
    answer=response.json()
    return {key:answer.get(key) for key in ('id','points','until','status')}


def mount_container(app,*,principal,network,config_path,state_dir,window_context,missing_local=None,unlisted=None):
    """`missing_local(publisher_agent_id)`, from the host, says what to do when a program on this computer that shows a
    view is not answering; without it the container says only that. `unlisted(publisher_agent_id)`, from the host, may
    say what to do about any other publisher nobody lists now, such as a placeholder the host knows; None keeps the
    container's own words."""
    hosts=HostReleases(config_path)
    current={};records={}
    advertisement={'schema':'capability-advertisement/1','capabilities':[CONFINED_CAPABILITY]}
    async def refresh(context,refs):
        async def read(ref):
            headers={'Authorization':'Bearer '+context['user']['token']}
            row=await network.client.get(network.plaza+'/api/resources/'+ref['id']+'/'+ref['version'],params={'digest':ref['digest']},headers=headers,timeout=10)
            row.raise_for_status()
            resolved=await network.client.post(network.plaza+'/api/operation-contracts/resolve',headers=headers,json={'ref':ref,'sourceMode':'parameters','grantedScopes':[]},timeout=10)
            resolved.raise_for_status();value=row.json();value['verification']=resolved.json()['verification'];return digest(ref),value
        for key,value in await asyncio.gather(*(read(ref) for ref in refs)):records[(context['actor'],key)]=value
    async def context_for(request):
        user=await principal(request);window=window_context(request)
        if not window or user.get('authentication')=='scoped-call':raise HTTPException(403,'A current browser window session is required.')
        context={'actor':user['id'],'window':window,'user':user};current[user['id']]=context
        # Revalidate selected published resources on every closed interaction.
        parts=request.url.path.split('/')
        if len(parts)>4 and parts[3]=='mounts':
            mount=host.mounts.get(parts[4])
            if mount and (mount['actor'],mount['window'])==(user['id'],window):
                body=await request.json();bindings=mount['session'].manifest['operations'];operation=body.get('operationId')
                refs=[entry['ref'] for entry in bindings if not operation or entry['id']==operation]
                await refresh(context,refs)
        return context
    async def csrf(request,context):
        expected=str(request.base_url).rstrip('/')
        origin=request.headers.get('origin');referer=request.headers.get('referer','')
        return request.headers.get('x-phemacast-view-request')=='1' and request.headers.get('x-terminal-window')==context['window'] and (origin==expected or not origin and referer.startswith(expected+'/'))
    async def load_view(context,value):
        runtime=hosts.runtime(value.get('hostRelease'))
        configured=json.loads(Path(config_path).read_text(encoding='utf-8')).get('views',[])
        peer=await current_publisher(network,context['user']['token'],value['publisherAgentId'])
        if not peer and str(value['publisherAgentId']).startswith('local-'):
            # A program on this computer that discovery does not list now: Plaza never lists one, so say what to do.
            raise PermissionError(missing_local(value['publisherAgentId']) if missing_local else MISSING_LOCAL)
        # A placeholder the host knows says what to do at once; waiting never brings it.
        advice=(unlisted(value['publisherAgentId']) if unlisted and not peer else None)
        if not peer and advice:raise PermissionError(advice)
        if not peer:
            await asyncio.sleep(PUBLISHER_RETRY_SECONDS)
            peer=await current_publisher(network,context['user']['token'],value['publisherAgentId'])
        if not peer:raise PermissionError(MISSING_PUBLISHER)
        await network.require_trusted(peer, context['user']['token'])
        declared=peer.get('meta',{}).get('phemacast_agent_views',{}).get('views',[])
        if value['manifestDigest']=='current':
            # A Phema that follows its publisher mounts the one release advertised now.
            matches=[row for row in declared if row.get('viewId')==value['viewId']]
            if len(matches)!=1 or not isinstance(matches[0].get('manifestDigest'),str):raise PermissionError('Current publisher does not advertise this view.')
            value={**value,'manifestDigest':matches[0]['manifestDigest']}
        else:
            matches=[row for row in declared if (row.get('viewId'),row.get('manifestDigest'))==(value['viewId'],value['manifestDigest'])]
        if len(matches)!=1:raise PermissionError('Current publisher does not advertise this exact view manifest.')
        previous=next((row for row in configured if (row['agentId'],row['viewId'])==(peer['id'],value['viewId'])),{})
        is_successor=bool(previous and previous['manifestDigest']!=value['manifestDigest'])
        if peer.get('localId'):
            # A program on this computer: its files come from 127.0.0.1, not from a Plaza address.
            clients=getattr(network,'local_clients',None)
            if not clients:raise PermissionError('This Terminal does not use local resources.')
            transport=LocalPublisherTransport(peer['id'],peer['localId'],clients,await clients.view_origin(peer['localId']))
        else:
            transport=PinnedPublisherTransport(peer['id'],peer['address'],client=network.client,allow_local=True)
        # Old per-view entries may preserve interface review preferences. They
        # never grant a connection or override current registration/advertisement.
        entry={**previous,'agentId':peer['id'],'viewId':value['viewId'],'origin':transport.origin,
               'manifestDigest':value['manifestDigest'],'manifestPath':matches[0]['manifestPath']}
        if is_successor:entry.pop('deploymentApproval',None)
        manifest=json.loads(await transport.manifest(entry['manifestPath'],512000))
        if manifest_digest(manifest)!=value['manifestDigest']:raise PermissionError('Exact accepted owner manifest changed.')
        if peer.get('localId') and (manifest['operations'] or manifest['dependencies']):
            raise PermissionError('A local publisher\'s view may call its agent only through composition references.')
        if manifest['dependencies']:
            compiler=manifest.get('extensions',{}).get('phemacast:dependencyAdmission',{}).get('pulse')
            if not await advertises(network,peer,compiler,context['user']['token']):raise PermissionError('Publisher dependency admission is not advertised.')
        await refresh(context,[binding['ref'] for binding in [*manifest['operations'],*manifest['dependencies']]])
        async def invoke(accepted_origin, wire, grant):
            # Recheck trust and the pinned identity/address for every operation,
            # including an already mounted view after trust has been revoked.
            await network.require_trusted(peer, current[context['actor']]['user']['token'])
            return await transport.invoke(accepted_origin, wire, grant)
        plan={'manifest':manifest,'assets':await transport.assets(manifest),'allowLocal':True,'transport':invoke,
            'runtime':runtime.reference(),'createEgressGuard':runtime.guard,'resourceRefs':[],'maxPoints':0,'title':entry.get('title',entry['viewId'])}
        if value.get('hostRelease'):plan['hostRelease']=value['hostRelease']
        interface=trusted_interface_approval(entry,peer,context,manifest,successor=is_successor)
        approved=entry.get('deploymentApproval',{})
        if interface is not None:
            plan['deploymentApproval']=interface
            plan['renewableInterface']=True
        elif (approved.get('actor')==context['actor'] and approved.get('window')==context['window']
                and approved.get('parameterDigest')==digest(value['parameters']) and approved.get('sourceMode')==value['sourceMode']
                and approved.get('expiresAt',0)>time.time()
                and all(not any(resolver(context,binding['ref'])['resource']['effects'].values()) for binding in manifest['operations'])):
            plan['deploymentApproval']={key:True for key in ('codeExecution','privateData','localNetwork')}
        return plan
    def resolver(context,ref):
        row=records.get((context['actor'],digest(ref)))
        if row is None:raise PermissionError('Fresh registry resolution is required.')
        return row
    def authorize(context,actor,entry,resource,value):
        # This is an additional review-scope fence. The real current owner ACL
        # runs at verified Plaza grant issuance and again at owner consumption.
        if actor!=context['actor']:return False
        bindings={**context['reviewManifest'].get('extensions',{}).get('phemacast:parameterBindings',{}),**entry.get('extensions',{}).get('phemacast:parameterBindings',{})}
        return all(pointer(value,path)==context['reviewParameters'][key] for path,key in bindings.items())
    async def dependency_admission(value):
        context=current[value['actor']]
        peer=await current_publisher(network,context['user']['token'],value['publisherAgentId'],keys=())
        if not peer:raise PermissionError('Dependency compiler publisher unavailable.')
        # Locate the exact admitted mount. Never take a compiler target or pulse
        # from arbitrary frame input, and never grant its declared effects here.
        session=next((mount['session'] for mount in host.mounts.values() if mount['actor']==value['actor']
            and mount['session'].digest==value['manifestDigest']),None)
        if session is None:raise PermissionError('Exact current owner mount required for dependency compilation.')
        pulse=session.manifest.get('extensions',{}).get('phemacast:dependencyAdmission',{}).get('pulse')
        if not await advertises(network,peer,pulse,context['user']['token']):raise PermissionError('Current publisher no longer advertises its compiler.')
        return await network.pulse(peer,pulse,value,context['user']['token'])
    from prompits.core import tls
    issuer=VerifiedOperationGrantIssuer(tls.async_client(base_url=network.plaza,timeout=15),
        user_context=lambda actor:(actor,{'Authorization':'Bearer '+current[actor]['user']['token']}),
        service_headers=lambda:{'X-Agent-Token':network.registration._token},service_actor_id=network.registration.agent_id,dependency_admission=dependency_admission)
    async def issue(**kwargs):
        # A container approved moments ago may not have registered with Plaza yet: register before asking for a grant.
        if not network.registration._token and callable(getattr(network.registration,'register_once',None)):
            await network.registration.register_once()
        issuer.service_actor_id=network.registration.agent_id
        return await issuer(**kwargs)
    host=AgentViewHost(principal=context_for,verify_csrf=csrf,recent_action=csrf,load_view=load_view,resolver=resolver,authorize=authorize,
        issue_grant=issue,journal=ReceiptJournal(Path(state_dir)/'agent-view-receipts'),advertisement=advertisement,approval_seconds=3600,max_mounts=16,
        hold_points=lambda context,agent_id,hold:plaza_hold(network,context['user']['token'],agent_id,hold),
        allow_agent=lambda context,agent_id,access:plaza_allow_agent(network,context['user']['token'],agent_id,access))
    mount_agent_view_routes(app,host)
    @app.post('/api/agent-views/host-release')
    async def host_release(request:Request):
        await host.context(request)
        try:return Response(json.dumps(hosts.reference()),media_type='application/json',headers={'Cache-Control':'no-store'})
        except PermissionError as exc:raise HTTPException(403,str(exc)) from exc
        except (ValueError,KeyError,OSError) as exc:raise HTTPException(409,'The approved generic host release is unavailable.') from exc
    @app.get('/api/agent-view-host-releases/{identity}/host.mjs')
    async def host_module(identity:str):
        try:code=hosts.module(identity)
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404,'Approved host module unavailable.') from exc
        return Response(code,media_type='text/javascript',headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff'})
    # The call client (and its notices) a host release carries; host.mjs loads it only when a view joins a call.
    @app.get('/api/agent-view-host-releases/{identity}/call-client.mjs')
    async def host_call_client(identity:str):
        try:code=hosts.call_client(identity)
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404,'Approved call client unavailable.') from exc
        return Response(code,media_type='text/javascript',headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff'})
    @app.get('/api/agent-view-host-releases/{identity}/call-client-notices.txt')
    async def host_call_notices(identity:str):
        try:text=hosts.call_client(identity,'call-client-notices.txt')
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404,'Approved call client notices unavailable.') from exc
        return Response(text,media_type='text/plain; charset=utf-8',headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff'})
    # A call's background and noise effects (call-effects.mjs, its notices and the files it reads), each only as captured;
    # host.mjs loads them only when the person turns an effect on.
    @app.get('/api/agent-view-host-releases/{identity}/call-effects/{name}')
    async def host_call_effects(identity:str,name:str):
        try:data=hosts.call_effects(identity,name)
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404,'Approved call effects unavailable.') from exc
        kind={'.mjs':'text/javascript','.js':'text/javascript','.wasm':'application/wasm','.svg':'image/svg+xml','.txt':'text/plain; charset=utf-8'}
        return Response(data,media_type=kind.get(Path(name).suffix,'application/octet-stream'),
            headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff',
                     **({'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'"} if name.endswith('.svg') else {})})
    @app.get('/api/agent-view-host-releases/{identity}/{name}.css')
    async def host_style(identity:str,name:str):
        try:style=hosts.style(identity,name+'.css')
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404,'Approved host style unavailable.') from exc
        return Response(style,media_type='text/css',headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff'})
    @app.get('/api/agent-view-runtime/{identity}/frame.js')
    async def frame_runtime(identity:str):
        try:runtime=hosts.runtime_by_digest(identity)
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404) from exc
        return Response(runtime.read(),media_type='application/javascript',headers={'Cache-Control':'public,max-age=31536000,immutable','X-Content-Type-Options':'nosniff'})
    @app.get('/api/agent-view-runtime/{identity}/frame')
    async def frame_document(identity:str):
        try:runtime=hosts.runtime_by_digest(identity)
        except (PermissionError,ValueError,KeyError,OSError) as exc:raise HTTPException(404) from exc
        runtime.verify()
        nonce=secrets.token_hex(20)
        body='<!doctype html><meta charset="utf-8"><main></main><script nonce="'+nonce+'" src="/api/agent-view-runtime/'+identity+'/frame.js"></script>'
        return HTMLResponse(body,headers={'Content-Security-Policy':"sandbox allow-scripts allow-forms; default-src 'none'; script-src 'nonce-"+nonce+"' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; media-src 'none'; font-src 'none'; frame-src 'none'; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",'Referrer-Policy':'no-referrer'})
    app.state.agent_view_host=host;app.state.agent_view_capability=CONFINED_CAPABILITY;app.state.agent_view_host_releases=hosts
    return host
