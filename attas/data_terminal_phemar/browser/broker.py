"""Generic reviewed-Phema transport; business operations run in owners."""
import asyncio
from fastapi import HTTPException


class CallUser(dict):
    """One call's copy of its window's user, whose token is the window login's current one at each use. A window
    renews its Plaza login while long calls run, and Plaza refuses the token a renewal replaced. `current` reads the
    login the call started with, so its account never changes; once that login ends, the call keeps its own token."""
    def __init__(self, user, current):
        super().__init__(user)
        self.current = current

    def __getitem__(self, key):
        value = super().__getitem__(key)
        if key != 'token':
            return value
        try:
            return self.current() or value
        except Exception:
            return value  # an unreadable login store leaves the call its own token

    def get(self, key, default=None):
        return self[key] if key == 'token' and key in self else super().get(key, default)


# What the Terminal's trust check leaves on a call's user when the call only waits (native_trust): the programs on this
# computer it calls that are not answering, or Plaza not confirming its agents just now.
WAIT_MARKS = ('_nativeTrustNotAnswering', '_nativeTrustUnconfirmed')


def refusal(user, detail):
    """The 403 for a call its Phema's authority refused. `following` gives each call its own copy of its user, so the
    refusal carries the trust check's marks from that copy: a scheduled run tells a program restarting from a 'no' by
    them (scheduled_runs.waiting_for). Without it a run never saw them (28410 .2i19, 2026-12-11)."""
    exc = HTTPException(403, detail)
    exc.trust = {key: user[key] for key in WAIT_MARKS if user.get(key)}
    return exc


# `has` (a meta section the card carries) narrows Network.data_sources' search for the sources that publish only their
# definitions; refused here, it left every source list in a Browser empty, each schema offering only Automatic.
DIRECTORY_FLAGS = {'force': bool, 'local': bool, 'view': str, 'key': str, 'pulse': str, 'q': str, 'pit_type': str,
                   'owner': str, 'address': str, 'role': str, 'practice': str, 'party': str, 'trusted': bool, 'has': str}


def directory_options(args):
    """A Browser process's directory lookup, checked: known options of the right kinds, ids and sections as short lists of
    names. Network.directory and Plaza check the search itself."""
    if not isinstance(args, dict):
        raise HTTPException(422, 'Invalid directory lookup.')
    options = {}
    for name, value in args.items():
        if name in DIRECTORY_FLAGS:
            if value is None:
                continue
            if type(value) is not DIRECTORY_FLAGS[name] or isinstance(value, str) and len(value) > 256:
                raise HTTPException(422, 'Invalid directory lookup.')
            options[name] = value
        elif name in ('id', 'keys', 'also'):
            items = [value] if isinstance(value, str) else value
            if (not isinstance(items, (list, tuple)) or len(items) > 200
                    or any(not isinstance(item, str) or not 0 < len(item) <= 256 for item in items)):
                raise HTTPException(422, 'Invalid directory lookup.')
            options[name] = list(items) if name == 'id' else tuple(items)
        else:
            raise HTTPException(422, 'Invalid directory lookup.')
    return options


class NetworkBroker:
    def __init__(self, store, network):
        self.store, self.network = store, network
        self.limit = asyncio.Semaphore(6)
        self.live = {}
        from .live import LiveHub
        self.live_hub = LiveHub()  # rows kept current for open views (live requests), in memory only
        # Subscriptions open views keep (phemacast:subscribe/1), in memory only: (id(child), path) -> its view's, and one
        # long wait to the site's Notify for each window with any (notify_wait.py).
        from .notify_wait import NotifyWaits
        self.subscribed = {}
        self.notify_waits = NotifyWaits(network, self.subscribed, following=self.following)
        self.subscription_hub = self.notify_waits.hub

    async def call(self, child, method, args):
        user = dict(child.user)
        # A Browser's calls go out under its window account's own registration (account_access.py).
        bind = getattr(self.network, 'bind_account', None)
        if bind: bind(user.get('id'))
        if method == 'native_authority':
            if not getattr(self, 'native_trust', None): return None
            await self.native_trust.apply(user, child.phema, force=True)
            child.user['_nativeTrust'] = user.get('_nativeTrust')
            waiting = {key: user[key] for key in (*WAIT_MARKS, '_nativeTrustNames') if user.get(key)}
            # No proof, but no 'no' either: the page records what it waits for, not that it needs approval (content.py).
            return user.get('_nativeTrust') or ({'waiting': waiting} if waiting else None)
        if method == 'directory':
            # One narrowed lookup, never Plaza's whole directory: only these options, as Network.directory takes them.
            return await self.network.directory(user['token'], **directory_options(args))
        if method == 'local_entries':
            return await self.network.local_entries(user['token'])
        if method == 'schema_query':
            return await self.network.schema_query(args['request'], user['token'])
        if method=='resolve_reference':
            return await self.resolve_for(user,getattr(child,'phema',None),args['reference'],args['inputs'],child=child)
        raise HTTPException(403, 'Unsupported Browser transport operation.')

    def following(self, user):
        """`user` for one call, following its window login's token while that login holds the token the call has."""
        scope = getattr(self, 'terminal_scope', None)
        if not scope or not user.get('token'):
            return dict(user)
        from ..window_sessions import window_scope
        binding = self.store.terminal_login(window_scope(scope, user.get('terminalWindow', '')))
        sid = binding['session_id'] if binding and binding.get('owner') == user.get('id') else None
        if not sid or (self.store.read_session(sid) or {}).get('access_token') != user['token']:
            return dict(user)
        return CallUser(user, lambda: (self.store.read_session(sid) or {}).get('access_token'))

    async def resolve_for(self, user, root, ref, inputs, child=None):
        """Resolve one reference of a reviewed Phema as `user`: a Browser's call, or a scheduled run's tick."""
        from phemacast.core.composition import reference_paths, walk_compositions
        from phemacast.core.composition_resolution import reference_contract
        from ..phema_security import check
        user = self.following(user)
        bind = getattr(self.network, 'bind_account', None)
        if bind: bind(user.get('id'))
        if getattr(self, 'native_trust', None):
            await self.native_trust.apply(user, root)
        if not root:raise HTTPException(403,'Phema authority is not initialized.')
        # The viewer's chosen data source travels with the reference; the reviewed contract is the rest of it.
        from ..source_choice import split
        try:reviewed,_=split(ref)
        except ValueError as exc:raise HTTPException(403,str(exc)) from exc
        match=next(((p,r) for _,p in walk_compositions(root) for r in reference_paths(p).values() if r['id']==ref['id'] and r['target']==ref['target'] and r['kind']==ref['kind']),None)
        if not match:raise HTTPException(403,'Reference is outside this Browser Phema.')
        if reference_contract(reviewed)!=reference_contract(match[1]):
            raise HTTPException(403,'Reference contract differs from the reviewed Phema.')
        try:rule=check(self.store,user,root,match[0],match[1],{'trigger':'manual'})
        except PermissionError as exc:raise refusal(user,str(exc)) from exc
        user['_permissionMaxPoints']=rule.get('maxPoints',0)
        async with self.limit:
            if 'phemacast:operation-binding' in ref.get('extensions',{}):
                if not getattr(self,'native_forms',None):raise HTTPException(409,'Native operation transport is not installed.')
                if child is None:raise HTTPException(409,'Native operations run only in an open Browser.')
                return await self.native_forms.read_reference(child,ref,inputs)
            result = await self.network.resolve_reference(ref, inputs, user, self.store)
        if child is not None and ref.get('refresh',{}).get('trigger') == 'stream':
            paths=[p for p,r in reference_paths(root).items() if r['id']==ref['id'] and reference_contract(r)==reference_contract(reviewed)]
            if paths:self.stream(child,paths[0],ref,inputs,user)
        if child is not None and isinstance(result,dict) and isinstance(result.get('value'),dict):
            paths=[p for p,r in reference_paths(root).items() if r['id']==ref['id'] and reference_contract(r)==reference_contract(reviewed)]
            if paths:
                self.keep_live(child,paths[0],result['value'].get('live'),user)
                self.keep_subscribed(child,paths[0],result['value'].get('subscribe'),user)
        return result

    def keep_live(self, child, path, request, user):
        """Keep the streams an answer names (phemacast:live/1) current for the view that asked; an answer naming none
        ends that reference's streams. The same streams again keep their connections."""
        from phemacast.core.data_requests import checked_live
        key=(id(child),'live:'+path)
        try:streams=checked_live(request) if request is not None else None
        except ValueError:streams=None
        running=self.live.get(key)
        if streams is not None and running is not None and getattr(running,'live_streams',None)==streams and not running.done():
            return
        if running:running.cancel()
        self.live.pop(key,None)
        if streams is None:
            if running is not None or (id(child),path) in self.live_hub.entries:self.live_hub.drop(child,path)
            return
        if len(self.live)>=16:return  # Bounded vendor sockets per Terminal; the view keeps polling.
        hub=self.live_hub;hub.start(child,path,streams)
        async def one(stream):
            publish=lambda part,status,rows,error,data=None,reason=None,stream_id=stream['id']:hub.publish(child,path,stream_id,part,status,rows,error,data,reason)
            from .live import run_stream,SourceStopped
            # Each end carries a reason code beside its sentence, so a view can name what stopped.
            try:
                await run_stream(self.network,self.store,user,stream,publish)
                publish(0,'unavailable',None,'The live stream ended. Refresh to reconnect.',reason='stream-ended')
            except asyncio.CancelledError:raise
            except SourceStopped:
                publish(0,'unavailable',None,'The program on this computer that sends these rows stopped. Start it again, then press Refresh.',reason='source-stopped')
            except PermissionError as exc:
                publish(0,'unauthorized',None,str(exc) or 'The vendor rejected your key or stream entitlement.',reason='unauthorized')
            except HTTPException as exc:
                publish(0,'unavailable',None,str(exc.detail)[:300],reason='refused')
            except Exception:
                publish(0,'unavailable',None,'The live stream stopped. Refresh to reconnect.',reason='stream-broken')
        async def run():
            await asyncio.gather(*(one(stream) for stream in streams))
        task=asyncio.create_task(run());task.live_streams=streams
        self.live[key]=task
        task.add_done_callback(lambda done,key=key:self.live.pop(key,None) if self.live.get(key) is done else None)

    def keep_subscribed(self, child, path, request, user):
        """Keep the subscriptions an answer names (phemacast:subscribe/1) for the view that asked, as keep_live keeps
        streams. Only an answer that carries a subscribe request changes them (the release lead's reading of the approved
        text, 2026-12-26): it ends the ones it no longer names, so one naming none ends them all, and the view is told
        `closed`; the same ones again change nothing. An answer without one, or with a malformed one, which is refused,
        leaves them as they are. At most MAX_SUBSCRIPTIONS in this Terminal; one more is refused and the view reads for
        itself."""
        from phemacast.core.data_requests import checked_subscribe
        from .notify_wait import MAX_SUBSCRIPTIONS, TOO_MANY
        if request is None:
            return
        try:subscriptions=checked_subscribe(request)
        except ValueError:return
        key=(id(child),path)
        kept=self.subscribed.get(key)
        if kept is not None and kept['subscriptions']==subscriptions:
            return
        self.subscribed.pop(key,None)
        window=(user.get('id'),user.get('terminalWindow',''))
        if not subscriptions:
            self.subscription_hub.tell(child,path,state='closed')
        elif sum(len(view['subscriptions']) for view in self.subscribed.values())+len(subscriptions)>MAX_SUBSCRIPTIONS:
            self.subscription_hub.start(child,path,subscriptions)
            self.subscription_hub.tell(child,path,state='closed',error=TOO_MANY)
        else:
            self.subscribed[key]={'child':child,'path':path,'subscriptions':subscriptions,'window':window}
            self.subscription_hub.start(child,path,subscriptions)
            self.notify_waits.changed(window,user)
        # The window that had them waits again with what is left, or stops (after the new set, so a window that keeps
        # subscribing keeps its wait and Notify's cursor).
        if kept is not None and (kept['window']!=window or key not in self.subscribed):
            self.notify_waits.changed(kept['window'])

    def drop_subscribed(self, child):
        """A closed Browser's subscriptions end, with what was kept for its views; its window's wait follows."""
        windows={self.subscribed.pop(key)['window'] for key in [k for k in self.subscribed if k[0]==id(child)]}
        self.subscription_hub.drop(child)
        for window in windows:self.notify_waits.changed(window)

    def stream(self, child, path, reference, inputs, user):
        """Keep one live delivery per stream reference, pushed into the mounted Browser."""
        from phemacast.core.composition import content_hash
        from ..content_references import live_reference
        key=(id(child),path)
        old=self.live.pop(key,None)
        if old:old.cancel()
        if len(self.live)>=16:return  # Bounded vendor sockets per Terminal; the reference keeps its open value.
        registration={k:getattr(self.network.registration,k,None) for k in ('agent_id','agent_name','public_url','_token')}
        state={'generation':None}
        async def snapshot(mount):
            return await child.call({'operation':'native-snapshot','method':'GET','mount':mount,'user':child.user,'registration':registration})
        async def deliver(value):
            mount=(child.snapshot or {}).get('id')
            if state['generation'] is None:
                # The Browser writes its whole resolution when it finishes; a
                # delivery made earlier would be overwritten, so wait for it.
                for _ in range(240):
                    current=await snapshot(mount)
                    results=(current.get('content') or {}).get('results') or {}
                    if path in results and not any(r.get('status')=='resolving' for r in results.values() if isinstance(r,dict)):break
                    await asyncio.sleep(.25)
                state['generation']=current['generation']
            for attempt in range(2):
                if state['generation'] is None:
                    state['generation']=(await snapshot(mount))['generation']
                try:
                    await child.call({'operation':'native-content','method':'POST','mount':mount,'user':child.user,'registration':registration,
                        'body':{'generation':state['generation'],'phemaDigest':content_hash(child.phema),'reference':path,'value':value}})
                    return
                except HTTPException as exc:
                    # The Browser moved to a new generation; read it once, then stop if the reference is gone.
                    if exc.status_code!=409 or attempt:raise
                    state['generation']=None
        async def run():
            try:await live_reference(self.network,self.store,user,reference,inputs,deliver)
            except asyncio.CancelledError:raise
            except PermissionError:
                try:await deliver({'status':'unauthorized','rows':[],'error':'The vendor rejected your key or stream entitlement.'})
                except Exception:pass
            except Exception:
                try:await deliver({'status':'unavailable','rows':[],'error':'The live vendor stream stopped. Refresh to reconnect.'})
                except Exception:pass
        task=asyncio.create_task(run())
        self.live[key]=task
        task.add_done_callback(lambda done,key=key:self.live.pop(key,None) if self.live.get(key) is done else None)

    async def close_child(self, child):
        # Every way a Browser closes ends here: free its protected session first.
        if getattr(self,'native_forms',None):self.native_forms.release(child)
        tasks=[self.live.pop(key) for key in [k for k in self.live if k[0]==id(child)]]
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        self.live_hub.drop(child)
        self.drop_subscribed(child)
