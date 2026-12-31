"""Opt-in generic mount/review routes; importing this never installs them."""
import asyncio
import inspect
from copy import deepcopy
import secrets,re
import time

from fastapi import HTTPException, Request

from prompits.core.capabilities import digest, negotiate
from .broker import AgentViewSession
from .contracts import ai_action_marks, ai_action_titles, ai_actions, calls, intro, check, exact, live_rows, subscribes, manifest_digest, resolve_contracts, validate_manifest, verify_assets, view_keys


# A page tells the host which views it shows about once a minute (shown()). A view no page has shown for this long was
# left by a reload, a closed tab or a stopped page.
SHOWN_SECONDS=180


async def result(value):
    return await value if inspect.isawaitable(value) else value

# What approve() answers for a review it no longer holds; candidate/node.mjs matches these exact words.
REVIEW_GONE='Review unavailable for this user/window.'


class AgentViewHost:
    """Required host adapters supply identity, CSRF, origin, ACL and transport.

    This owns discardable mount/review metadata only. Durable application data,
    preferences, snapshots and jobs remain in their existing owning backends.
    All approvals expire and bind original user/window/parameters/release.
    """
    def __init__(self, *, principal, verify_csrf, recent_action, load_view,
                 resolver, authorize, issue_grant, journal, advertisement,
                 approval_seconds=600, max_mounts=8, hard_mounts=None, hold_points=None, allow_agent=None):
        self.principal,self.verify_csrf,self.recent_action=principal,verify_csrf,recent_action
        self.load_view,self.resolver,self.authorize=load_view,resolver,authorize
        self.issue_grant,self.journal,self.advertisement=issue_grant,journal,advertisement
        self.approval_seconds,self.max_mounts=approval_seconds,max_mounts
        self.hard_mounts=hard_mounts if hard_mounts is not None else max_mounts*4
        # `hold_points(context, agent_id, hold)`: points the window's account holds for one resource an agent keeps.
        self.hold_points=hold_points
        # `allow_agent(context, agent_id, access)`: the window's account names an agent on the lists of one resource
        # `agent_id` keeps, in Plaza, or takes it off them (adding a Persona to a forum).
        self.allow_agent=allow_agent
        self.reviews={};self.mounts={}

    async def context(self,request):
        context=await result(self.principal(request))
        if not isinstance(context,dict) or not context.get('actor') or not context.get('window'):
            raise HTTPException(401,'A verified host user and window are required.')
        if request.method!='GET' and not await result(self.verify_csrf(request,context)):
            raise HTTPException(403,'Host session/CSRF check failed.')
        return context

    def prune(self):
        for identity,review in list(self.reviews.items()):
            if review['expiresAt']<=time.time():del self.reviews[identity]
        for identity,mount in list(self.mounts.items()):
            if mount['session'].approval['expiresAt']<=time.time():
                mount['session'].close()
                # A trusted interface keeps only its bounded mount metadata.
                # It receives no further authority until current trust, assets,
                # registry resources and the original window are checked again.
                if not mount.get('renewal'):del self.mounts[identity]

    async def review(self,context,value):
        self.prune()
        exact(value,['publisherAgentId','viewId','manifestDigest','parameters','sourceMode'],['hostRelease'])
        if 'hostRelease' in value and (not isinstance(value['hostRelease'],str) or not re.fullmatch('[a-f0-9]{64}',value['hostRelease'])):
            raise ValueError('Pin one approved generic host release.')
        if value['sourceMode'] not in ('parameters','snapshot'):raise ValueError('Select parameters or snapshot.')
        plan=await result(self.load_view(context,value))
        if value.get('hostRelease')!=plan.get('hostRelease'):raise PermissionError('Reviewed generic host release differs.')
        manifest=validate_manifest(plan['manifest'],allow_local=plan.get('allowLocal') is True)
        if value['manifestDigest']=='current':
            # Follows its publisher: review and pin the release that publisher advertises now.
            value={**value,'manifestDigest':manifest_digest(manifest)}
        if (manifest_digest(manifest)!=value['manifestDigest'] or manifest['viewId']!=value['viewId']
                or manifest['publisher']['agentId']!=value['publisherAgentId']):
            raise PermissionError('Accepted publisher view differs from the requested exact release.')
        if not negotiate(manifest['requirements'],self.advertisement)['compatible']:
            raise ValueError('Required client capability is unsupported.')
        verify_assets(manifest,plan['assets'])
        contracts=resolve_contracts(manifest,lambda ref:self.resolver(context,ref))
        parameters=check(manifest['parameterSchema'],value['parameters'])
        identity=secrets.token_urlsafe(24)
        material={'manifestDigest':value['manifestDigest'],'parameterDigest':digest(parameters),
            'sourceMode':value['sourceMode'],'resourceRefs':plan.get('resourceRefs',[]),'maxPoints':plan.get('maxPoints',0)}
        if plan.get('hostRelease'):
            material.update(hostRelease=plan['hostRelease'],runtimeDigest=plan['runtime']['digest'])
        review={'actor':context['actor'],'window':context['window'],'plan':plan,'manifest':manifest,
            'parameters':parameters,'material':material,'reviewDigest':digest(material),
            'expiresAt':time.time()+self.approval_seconds}
        # Pending reviews are also bounded; they never load active owner code. The bound is the window's hard one: a busy
        # window that reloads reviews all its views before the first is approved, and with max_mounts here the 17th
        # dropped the first, which then never opened. A page that reloads or closes while its
        # review is on the way leaves that review pending, so a full window makes room instead of refusing, as approve()
        # does for mounts: this view's oldest pending review first, then the window's oldest. A dropped review runs no
        # code and grants nothing; approving it later answers REVIEW_GONE, and its page asks for a new one (node.mjs).
        mine=[key for key,r in self.reviews.items() if r['actor']==context['actor'] and r['window']==context['window']]
        if len(mine)>=self.hard_mounts:
            view=(manifest['publisher']['agentId'],manifest['viewId'])
            same=[key for key in mine if (self.reviews[key]['manifest']['publisher']['agentId'],
                self.reviews[key]['manifest']['viewId'])==view]
            for key in (same+[key for key in mine if key not in same])[:len(mine)-self.hard_mounts+1]:del self.reviews[key]
        self.reviews[identity]=review
        return {'reviewId':identity,'reviewDigest':review['reviewDigest'],'manifestDigest':value['manifestDigest'],
            'publisher':manifest['publisher'],'viewId':manifest['viewId'],'origin':manifest['origin'],'release':manifest['release'],
            'disclosure':manifest['disclosure'],'sourceMode':value['sourceMode'],'maxPoints':material['maxPoints'],
            'operations':[{'id':entry['id'],'effects':contracts[entry['id']]['effects'],
                'classification':entry['classification'],'ref':entry['ref']} for entry in manifest['operations']],
            **({'deploymentApproval':plan['deploymentApproval']} if plan.get('deploymentApproval') else {})}

    async def approve(self,request,context,identity,value):
        self.prune();exact(value,['reviewDigest','codeExecution','privateData','localNetwork'])
        review=self.reviews.get(identity)
        if not review or (review['actor'],review['window'])!=(context['actor'],context['window']):
            raise PermissionError(REVIEW_GONE)
        if value['reviewDigest']!=review['reviewDigest'] or not await result(self.recent_action(request,context)):
            raise PermissionError('Exact reviewed input and a recent explicit host action are required.')
        if any(type(value[key]) is not bool for key in ('codeExecution','privateData','localNetwork')):
            raise ValueError('Provide separate disclosure choices.')
        manifest,plan=review['manifest'],review['plan'];publisher=manifest['publisher']
        view=(publisher.get('agentId') if isinstance(publisher,dict) else publisher,manifest['viewId'])
        mine=[key for key,m in self.mounts.items() if m['actor']==context['actor'] and m['window']==context['window']]
        if len(mine)>=self.max_mounts:
            # A reloaded page never closes the mounts it had, so the window's limit makes room instead of refusing. It
            # drops only a view no page still shows (shown()), the one shown longest ago first. A view on screen is never
            # dropped for another: the window goes over its limit instead (2026-12-12: in a window showing 21 views,
            # Trader View's 概要 part dropped its own list part, and AI apps could no longer reach the list). Only past
            # hard_mounts does the view shown longest ago go, on screen or not.
            now=time.time();oldest=min(mine,key=lambda key:self.mounts[key].get('shown',0))
            if now-self.mounts[oldest].get('shown',0)>SHOWN_SECONDS or len(mine)>=self.hard_mounts:
                self.mounts.pop(oldest)['session'].close()
        mount_id=secrets.token_urlsafe(24)
        session=self.create_session(context,review,mount_id,value)
        renewal=deepcopy(value) if plan.get('renewableInterface') is True else None
        # The actions this reviewed release offers AI apps. The container checks a call against this record, never
        # against a list the page or the AI app supplies.
        actions=ai_actions(manifest)
        # Their titles in each language the view publishes (phemacast:ui), so the person is asked in the Terminal's own.
        titles=ai_action_titles(manifest)
        self.mounts[mount_id]={'actor':context['actor'],'window':context['window'],'session':session,'view':view,
            'renewal':renewal,'lock':asyncio.Lock(),'hostRelease':plan.get('hostRelease'),'aiActions':actions,
            'aiActionTitles':titles,'aiActionMarks':ai_action_marks(manifest),'shown':time.time()}
        del self.reviews[identity]
        return {'mountId':mount_id,'manifestDigest':session.digest,'title':plan.get('title',manifest['viewId']),'aiActions':deepcopy(actions),
            'html':manifest['html'],'parameters':review['parameters'],'sourceMode':session.source_mode,
            'assets':{key:{'text':data.decode(),'digest':manifest['assets'][key]['digest']} for key,data in plan['assets'].items()},
            **({'runtime':plan['runtime']} if plan.get('runtime') else {}),
            **({'hostRelease':plan['hostRelease']} if plan.get('hostRelease') else {}),
            # Only a release that declares live rows is given a live stream (contracts.LIVE_ROWS).
            **({'live':True} if live_rows(manifest) else {}),
            # Only a release that declares subscribed entries is given them (contracts.SUBSCRIBE).
            **({'subscribe':True} if subscribes(manifest) else {}),
            # Only a release that declares calls may ask its container to join one, and only on the servers it names.
            **({'calls':calls(manifest)} if calls(manifest) else {}),
            # Only a release that declares keys has the frame stop the browser's own action for them (contracts.KEYS).
            **({'keys':view_keys(manifest)} if view_keys(manifest) else {})}

    def create_session(self,context,review,mount_id,value):
        manifest,plan=review['manifest'],review['plan']
        approval={'actor':context['actor'],'mountId':mount_id,'manifestDigest':manifest_digest(manifest),
            'expiresAt':review['expiresAt'],'resourceRefs':review['material']['resourceRefs'],
            'maxPoints':review['material']['maxPoints'],**{key:value[key] for key in ('codeExecution','privateData','localNetwork')}}
        guard=plan.get('egressGuard')
        if callable(plan.get('createEgressGuard')):
            guard=plan['createEgressGuard'](actor=context['actor'],mount_id=mount_id,manifest_digest=approval['manifestDigest'],
                publisher_origin=manifest['origin'],expires_at=review['expiresAt'])
        session=AgentViewSession(manifest,actor=context['actor'],mount_id=mount_id,approved_digest=approval['manifestDigest'],
            assets=plan['assets'],resolver=lambda ref:self.resolver(context,ref),
            authorize=lambda *args:self.authorize({**context,'reviewParameters':review['parameters'],'reviewManifest':manifest},*args),issue_grant=self.issue_grant,
            transport=plan['transport'],journal=self.journal,advertisement=self.advertisement,
            parameters=review['parameters'],source_mode=review['material']['sourceMode'],
            allow_local=plan.get('allowLocal') is True,egress_guard=guard,approval=approval)
        return session

    async def renew_interface(self,context,identity,mount):
        async with mount['lock']:
            previous=mount['session']
            if previous.approval['expiresAt']>time.time():return
            manifest=previous.manifest
            reference={'publisherAgentId':manifest['publisher']['agentId'],'viewId':manifest['viewId'],
                'manifestDigest':previous.digest,'parameters':previous.parameters,'sourceMode':previous.source_mode,
                **({'hostRelease':mount['hostRelease']} if mount.get('hostRelease') else {})}
            reviewed=await self.review(context,reference)
            review=self.reviews.pop(reviewed['reviewId'])
            choices={key:mount['renewal'][key] for key in ('codeExecution','privateData','localNetwork')}
            if review['plan'].get('renewableInterface') is not True or review['plan'].get('deploymentApproval')!=choices:
                raise PermissionError('Trusted interface access changed. Reload this Phema to reconnect.')
            if self.mounts.get(identity) is not mount:
                raise PermissionError('View was closed while reconnecting.')
            replacement=self.create_session(context,review,identity,choices)
            previous.close();mount['session']=replacement

    async def interact(self,request,context,identity,operation,value):
        self.prune();mount=self.mounts.get(identity)
        if not mount or (mount['actor'],mount['window'])!=(context['actor'],context['window']):
            raise PermissionError('Mounted view unavailable for this user/window.')
        mount['shown']=time.time()
        if operation=='intro':
            # The first-open intro the reviewed release publishes (contracts.INTRO), for the window's How to Use and
            # its first opening. `key` names this view's intro version, for the Terminal's record that it was seen.
            manifest=mount['session'].manifest;found=intro(manifest)
            if not found:return {'intro':None}
            key=manifest_digest({'publisher':manifest['publisher']['agentId'],'view':manifest['viewId'],'intro':found['id']})
            return {'intro':{**found,'key':key}}
        if mount['session'].approval['expiresAt']<=time.time() and operation!='close':
            # Renewal only precedes a new proposal or a receipt observation.
            # Never resend an invocation or carry old write confirmations over. A hold is asked once, after the
            # person's yes, so it may renew too, as may a change to who may open a resource.
            if operation not in ('propose','mode-propose','status','hold-points','allow-agent'):
                raise PermissionError('View session expired while confirming. Review this action again.')
            await self.renew_interface(context,identity,mount)
        broker=mount['session']
        if operation in ('confirm','mode-confirm') and not await result(self.recent_action(request,context)):
            raise PermissionError('A recent explicit host action is required.')
        if operation=='propose':return broker.propose(value)
        if operation=='confirm':return {'confirmationId':broker.confirm(value)}
        if operation=='mode-propose':return broker.propose_mode(value)
        if operation=='mode-confirm':return {'confirmationId':broker.confirm_mode(value)}
        if operation=='set-mode':return broker.change_mode(value)
        if operation=='invoke':return await broker.invoke(value)
        if operation=='status':return await broker.status(value)
        if operation=='hold-points':
            # Points the person holds for one resource the view's own agent keeps (a bid), after their yes in the
            # container's own dialog. The agent is the mount's publisher: a view never names another. A hold may name
            # a payee, another agent whose owner the view's agent pays from it when it settles (a forum session asked
            # at its price); only the view's agent settles or releases it.
            if self.hold_points is None:raise PermissionError('This Terminal cannot hold points.')
            if not await result(self.recent_action(request,context)):
                raise PermissionError('A recent explicit host action is required.')
            exact(value,['requestId','agentId','resource','points','until'],['payeeAgentId'])
            if value['agentId']!=mount['view'][0]:raise PermissionError('A view holds points only for its own agent.')
            if (not isinstance(value['requestId'],str) or not re.fullmatch(r'view:[A-Za-z0-9-]{1,100}',value['requestId'])
                    or type(value['points']) is not int or not 0<value['points']<=1_000_000):
                raise ValueError('Provide one hold.')
            payee=value.get('payeeAgentId')
            if 'payeeAgentId' in value and (not isinstance(payee,str) or payee==value['agentId']
                    or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@+-]{0,199}',payee)):
                raise ValueError('Provide one hold.')
            return await result(self.hold_points(context,mount['view'][0],
                {key:value[key] for key in ('requestId','resource','points','until','payeeAgentId') if key in value}))
        if operation=='allow-agent':
            # An agent named on one of the view's own agent's resources' lists in Plaza, or taken off them, after the
            # person's yes in the container's own dialog. Such an agent may see and open the resource, never change it;
            # Plaza decides whether the person may change the lists. A view never names another keeper.
            if self.allow_agent is None:raise PermissionError('This Terminal cannot change who may open a resource.')
            if not await result(self.recent_action(request,context)):
                raise PermissionError('A recent explicit host action is required.')
            exact(value,['resource','member','allow'])
            if (not isinstance(value['resource'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}',value['resource'])
                    or not isinstance(value['member'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@+/-]{0,299}',value['member'])
                    or value['member']==mount['view'][0] or type(value['allow']) is not bool):
                raise ValueError('Name one resource, one agent and whether it is allowed.')
            return await result(self.allow_agent(context,mount['view'][0],
                {key:value[key] for key in ('resource','member','allow')}))
        if operation=='close':
            broker.close();del self.mounts[identity];return {'closed':True}
        raise ValueError('Undeclared host interaction.')

    async def shown(self,context,value):
        """The views a page shows now, by mount id: each of this user's and window's is marked shown, so a full window
        keeps it. An id that isn't theirs is skipped."""
        exact(value,['mountIds'])
        ids=value['mountIds']
        if not isinstance(ids,list) or len(ids)>200 or not all(isinstance(i,str) and re.fullmatch('[A-Za-z0-9_-]{1,200}',i) for i in ids):
            raise ValueError('Name up to 200 mounted views.')
        now,count=time.time(),0
        for identity in ids:
            mount=self.mounts.get(identity)
            if mount and (mount['actor'],mount['window'])==(context['actor'],context['window']):
                mount['shown']=now;count+=1
        return {'shown':count}


def mount_agent_view_routes(app,host,*,prefix='/api/agent-views'):
    """Explicit candidate adoption only; no auto-mount or owner business imports."""
    async def body(request):
        if len(await request.body())>300000:raise HTTPException(413,'View request is too large.')
        try:return await request.json()
        except ValueError as exc:raise HTTPException(422,'Provide a typed view request.') from exc
    async def handle(request,callback):
        context=await host.context(request)
        try:return await callback(context,await body(request))
        except PermissionError as exc:raise HTTPException(403,str(exc)) from exc
        except (ValueError,KeyError) as exc:raise HTTPException(409,'View contract or revision changed; review before retrying.') from exc
    @app.post(prefix+'/reviews')
    async def review(request:Request):return await handle(request,lambda context,value:host.review(context,value))
    @app.post(prefix+'/reviews/{identity}/approve')
    async def approve(identity:str,request:Request):return await handle(request,lambda context,value:host.approve(request,context,identity,value))
    @app.post(prefix+'/shown')
    async def shown(request:Request):return await handle(request,lambda context,value:host.shown(context,value))
    @app.post(prefix+'/mounts/{identity}/{operation}')
    async def interact(identity:str,operation:str,request:Request):
        return await handle(request,lambda context,value:host.interact(request,context,identity,operation,value))
