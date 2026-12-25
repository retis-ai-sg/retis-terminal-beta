"""Deferred content lifecycle within a Terminal-owned Browser worker."""
import asyncio
import hashlib
import json
import copy
import time
from fastapi import HTTPException
from phemacast.core.composition import composition, content_hash, reference_paths
from phemacast.core.composition_resolution import AuthorizationPending, ResolutionStore, CompositionResolver
from ..content_policy import effective, POLICY_FIELDS


def waiting_result(marks, phema, ref):
    """What a panel shows when the trust check only waits (broker.WAIT_MARKS): the program on this computer that isn't
    answering, or Plaza not confirming the page's agents just now. The window reloads the page by itself for either."""
    from .engine import TRUST_UNCONFIRMED, not_answering
    panels, waits = not_answering(marks, phema)
    if not waits: return {'status': 'blocked', 'reason': TRUST_UNCONFIRMED}
    agent = (ref.get('target') or {}).get('agentId')
    return next((said for said in panels.values() if isinstance(agent, str) and said['program'] == agent.removeprefix('local-')), waits)


def settled(content):
    """Page content as a snapshot keeps it: a panel that waited for the trust check is unavailable there, since the window
    reloads a page that waits and a snapshot would wait for good."""
    return {**content, 'results': {id: {'status': 'unavailable', 'reason': 'source-unavailable'}
                                   if isinstance(result, dict) and result.get('waiting') is True else result
                                   for id, result in (content.get('results') or {}).items()},
            **({'components': {name: settled(child) for name, child in content['components'].items()}} if content.get('components') else {})}


def setup_content(engine, instance, user):
    async def resolve(ref, inputs, context):
        return await engine.network.resolve_reference(ref, inputs, user, engine.store)
    from ..phema_security import approval, check
    from ..source_choice import choosable
    async def authorize(current,ref,context):
        waiting=None
        # Plaza's current decision for this viewer approves pulse links to agents it trusts.
        if hasattr(engine.network,'native_authority') and ref.get('kind')=='pulse':
            proof=await engine.network.native_authority()
            waiting=(proof or {}).get('waiting')
            user['_nativeTrust']=None if waiting else proof
        try:rule=check(engine.store,user,instance['phema'],current,ref,context)
        except PermissionError:
            # A program restarting, or Plaza not answering just now, is not a 'no'. Kept as one, the page asked for
            # approval after trust was back, until something read it again.
            if waiting and not approval(engine.store,user,instance['phema']):
                raise AuthorizationPending(waiting_result(waiting,instance['phema'],ref)) from None
            raise
        # The host classifies every pulse as an action, a canonical data read included. Its last result may still
        # be shown again after a reload: showing it runs and spends nothing, and the approval above still applies.
        # The resolver uses this rule only to decide that.
        if choosable(ref) and not any(((ref.get('extensions') or {}).get('phemacast:operation-effects') or {}).values()):
            return {**rule,'effect':'read'}
        return rule
    instance['_contentResolver'] = CompositionResolver(ResolutionStore(engine.store.path.parent/'composition-results.sqlite'), {k: resolve for k in ('pulse','api','channel','phemar-snapshot','phemar-generate','asset')},authorize=authorize)
    instance['_contentLock'] = asyncio.Lock()


def kept_scope(engine, user):
    # Results are kept for this account in this Terminal window on this Plaza. The sign-in token is not part of
    # the scope: it changes at every session renewal and sign-in, so a reload or restart found none of them.
    return hashlib.sha256(json.dumps([engine.settings_fingerprint(user['id']), getattr(engine.network, 'plaza', '')]).encode()).hexdigest()


async def refresh_content(engine, instance, user, *, references=None, trigger='open', interaction_inputs=None):
    if not instance.get('phema'): return
    if '_contentResolver' not in instance: setup_content(engine, instance, user)
    async with instance['_contentLock']:
        generation = instance['generation']
        params = {k: v['default'] for k, v in instance['entry']['design']['params'].items() if 'default' in v}
        async def update(id, state):
            if instance['generation'] == generation:
                instance.setdefault('content', {}).setdefault('results', {})[id] = state
                instance['sequence'] += 1
                log_notes(instance, id, state)
        result = await instance['_contentResolver'].resolve(effective(instance['phema'],instance.get('contentOverrides',{})), params, owner=user['id'], authorization_scope=kept_scope(engine, user), refresh=references, trigger=trigger, previous=instance.get('content'), on_update=update, interaction_inputs=interaction_inputs)
        if instance['generation'] == generation:
            instance['content'] = result; instance['sourceMode'] = 'parameters'; instance['sequence'] += 1


NO_EFFECTS = ('writesState', 'externalSend', 'paidExecution', 'startsJob', 'opensStream')


def light_reads(instance, refs):
    """Whether these references are light reads: each costs nothing (its permission rule allows at most 0 points) and
    declares none of an action's effects (phemacast:operation-effects, every one false), such as a view's own progress
    read. A view's interaction on them answers beside the page's other calls instead of waiting for them; every other
    reference keeps running one at a time under the page's content lock."""
    from phemacast.core.composition_permissions import manifest
    try:
        node = composition(instance['phema'])
        declared = (manifest(instance['phema']) or {}).get('references') or []
    except (KeyError, TypeError, ValueError):
        return False
    rules = {rule.get('id'): rule for rule in declared if isinstance(rule, dict)}
    found = {ref.get('id'): ref for ref in node.get('references') or [] if isinstance(ref, dict)}
    def light(id):
        effects = ((found.get(id) or {}).get('extensions') or {}).get('phemacast:operation-effects')
        return ((rules.get(id) or {}).get('maxPoints') == 0 and isinstance(effects, dict) and set(effects) == set(NO_EFFECTS)
                and all(effects[name] is False for name in NO_EFFECTS))
    return bool(refs) and all(light(id) for id in refs)


async def read_light(engine, instance, user, references, interaction_inputs):
    """A light read (light_reads), resolved without the page's content lock. It writes only its own references'
    results into the page's content, so a call still running on the page keeps everything else as it was."""
    if not instance.get('phema'): return
    if '_contentResolver' not in instance: setup_content(engine, instance, user)
    generation = instance['generation']
    params = {k: v['default'] for k, v in instance['entry']['design']['params'].items() if 'default' in v}
    def keep(id, state):
        if instance['generation'] == generation and id in references:
            instance.setdefault('content', {}).setdefault('results', {})[id] = state
            instance['sequence'] += 1
    async def update(id, state):
        keep(id, state)
    result = await instance['_contentResolver'].resolve(effective(instance['phema'],instance.get('contentOverrides',{})), params, owner=user['id'], authorization_scope=kept_scope(engine, user), refresh=list(references), trigger='manual', previous=instance.get('content'), on_update=update, interaction_inputs=interaction_inputs)
    for id in references:
        if id in ((result or {}).get('results') or {}): keep(id, result['results'][id])


async def run_content(engine, instance, user, changed=None):
    refs = reference_paths(effective(instance['phema'],instance.get('contentOverrides',{})))
    try: await refresh_content(engine, instance, user, references=changed)
    except asyncio.CancelledError: raise
    except Exception as exc:
        instance['content']={'status':'partial','error':type(exc).__name__,'results':{}}
        instance['sequence']+=1
        return
    intervals = {id: r['refresh']['seconds'] for id,r in refs.items() if r.get('refresh', {}).get('trigger') == 'interval'}
    if not intervals: return
    loop=asyncio.get_running_loop(); due={id:loop.time()+seconds for id,seconds in intervals.items()}
    while True:
        await asyncio.sleep(max(0, min(due.values())-loop.time()))
        pending=[id for id,at in due.items() if at<=loop.time()]
        await refresh_content(engine, instance, user, references=pending, trigger='interval')
        for id in pending:due[id]=loop.time()+intervals[id]


def log_notes(instance, reference, state):
    """One terminal.log line per note a panel's source attached, such as a listing without data.

    Each note is written once per Browser, so refreshes do not repeat it; only the listing and the source's fixed message.
    """
    import sys, time
    value = (state or {}).get('value') if isinstance(state, dict) else None
    notes = value.get('notes') if isinstance(value, dict) else None
    if not isinstance(notes, list):
        return
    seen = instance.setdefault('_loggedNotes', set())
    for note in notes[:50]:
        if not isinstance(note, dict) or not isinstance(note.get('message'), str):
            continue
        listing = note.get('instrument') if isinstance(note.get('instrument'), str) else ''
        key = (reference, listing, note['message'])
        if key in seen or len(seen) >= 500:
            continue
        seen.add(key)
        print(time.strftime('%Y-%m-%d %H:%M:%S%z') + ' INFO:     Phema content: ' + str(reference) + ' — '
              + (listing + ': ' if listing else '') + note['message'], file=sys.stderr, flush=True)


def missing_snapshot(action, snapshot_id):
    """One WARNING line in terminal.log, so a report shows why a snapshot was unavailable."""
    import sys, time
    shown = 'an empty id' if not snapshot_id else 'snapshot ' + str(snapshot_id)[:8] + '…'
    print(time.strftime('%Y-%m-%d %H:%M:%S%z') + ' WARNING:  Phema content: ' + action + ' asked for ' + shown + ', which this Terminal does not have.',
          file=sys.stderr, flush=True)


async def content_route(engine, instance, request, user):
    store = ResolutionStore(engine.store.path.parent/'composition-results.sqlite')
    if request.method == 'GET':
        return {'snapshots': [s for s in store.list(user['id'], instance['phema']['id']) if s['browserSnapshot']], 'current': engine.public(instance).get('content'), 'sourceMode': instance.get('sourceMode', 'parameters'), 'references':reference_paths(effective(instance['phema'],instance.get('contentOverrides',{}))),
                'dataSources':await data_sources(engine,instance,user)}
    body = await request.json()
    if body.get('operation') in ('source-default','source-block','source-display'):
        # One source per schema: the Phema's default for a schema, one block's own choice for one of its schemas, or
        # whether blocks show their sources. None returns a schema to the automatic choice or the Phema default.
        from ..source_choice import blocks, choose_default, choose_for_block, model_of, show_source
        refs=reference_paths(instance['phema']);overrides=instance.get('contentOverrides',{});changed=[]
        if body['operation']=='source-display':
            if not isinstance(body.get('show'),bool):raise HTTPException(422,'Say whether blocks show their sources.')
            overrides=show_source(overrides,body['show'])
        else:
            schema=body.get('schema');path=body.get('reference');entry=None
            if not isinstance(schema,str) or (body['operation']=='source-block' and not isinstance(path,str)):raise HTTPException(422,'Name a schema (and, for a block, the block).')
            if body.get('source') is not None:
                directory=await engine.network.data_sources(user.get('token',''))
                entry=next((e for e in directory if isinstance(e,dict) and e.get('id')==body['source']),None)
                found=[s for f in blocks(refs).values() for s in f if s['id']==schema]
                from ..source_choice import usable, fetches
                if entry is None or not found or not usable(entry) or not fetches(entry) or not model_of(entry,found[0]):raise HTTPException(422,'Choose one of the listed data sources.')
            try:overrides,changed=(choose_default(overrides,refs,schema,entry) if body['operation']=='source-default' else choose_for_block(overrides,refs,path,schema,entry))
            except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        instance['contentOverrides']=overrides;instance['sequence']+=1
        from ..source_choice import choosable
        refresh=[p for p in changed if choosable(refs.get(p) or {})]
        if refresh and instance.get('sourceMode')!='snapshot':
            old=instance.get('_contentTask')
            if old:old.cancel();await asyncio.gather(old,return_exceptions=True)
            instance['_contentTask']=asyncio.create_task(run_content(engine,instance,user,changed=[]))
            start_manual(engine,instance,user,refresh)
        return {'contentOverrides':overrides,'changed':changed,'dataSources':await data_sources(engine,instance,user)}
    if body.get('operation')=='source':
        # The viewer's data source for this Browser's data panels, or (with `reference`) for one panel, from the menu
        # in its heading; None returns them to the automatic choice.
        from ..source_choice import apply, apply_one, by_panel, candidates
        refs=reference_paths(instance['phema']);entry=None;path=body.get('reference')
        if path is not None and not isinstance(path,str):raise HTTPException(422,'Name one data panel.')
        if body.get('source') is not None:
            directory=await engine.network.data_sources(user.get('token',''))
            listed={row['id'] for row in (by_panel(directory,refs,{}).get(path,{}).get('sources',[]) if path else candidates(directory,refs)['sources'])}
            entry=next((e for e in directory if isinstance(e,dict) and e.get('id')==body['source']),None)
            if entry is None or body['source'] not in listed:raise HTTPException(422,'Choose one of the listed data sources.')
        try:overrides,changed=(apply_one(instance.get('contentOverrides',{}),refs,path,entry) if path else apply(instance.get('contentOverrides',{}),refs,entry))
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        instance['contentOverrides']=overrides;instance['sequence']+=1
        if changed and instance.get('sourceMode')!='snapshot':
            # Interval panels keep their schedule; the changed panels read from their new source now, as ↻ does.
            old=instance.get('_contentTask')
            if old:old.cancel();await asyncio.gather(old,return_exceptions=True)
            instance['_contentTask']=asyncio.create_task(run_content(engine,instance,user,changed=[]))
            start_manual(engine,instance,user,changed)
        return {'contentOverrides':overrides,'changed':changed,'dataSources':await data_sources(engine,instance,user)}
    if body.get('operation')=='configure':
        from phemacast.core.composition import validate_reference
        path=body.get('reference');ref=reference_paths(instance['phema']).get(path)
        values=body.get('values')
        if not ref or not isinstance(values,dict) or set(values)-POLICY_FIELDS:raise HTTPException(422,'Select a reference and its refresh/failure settings.')
        try:validate_reference({**ref,**values})
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        from ..source_choice import FIELD, SOURCES
        before=instance.get('contentOverrides',{}).get(path) or {}  # Refresh settings keep the block's chosen sources.
        instance.setdefault('contentOverrides',{})[path]={**copy.deepcopy(values),**{k:copy.deepcopy(before[k]) for k in (FIELD,SOURCES) if before.get(k)}}
        instance['sequence']+=1
        # Restart only the content scheduler, never financial datasets/streams.
        old=instance.get('_contentTask')
        if old:old.cancel();await asyncio.gather(old,return_exceptions=True)
        if instance.get('sourceMode')!='snapshot':instance['_contentTask']=asyncio.create_task(run_content(engine,instance,user,changed=[]))
        return {'reference':path,'values':values,'contentOverrides':instance['contentOverrides']}
    if body.get('operation') == 'capture':
        content=settled(copy.deepcopy(instance.get('content',{})))
        paths,label=body.get('references'),body.get('label')
        if label is not None and (not isinstance(label,str) or not label.strip() or len(label)>120):raise HTTPException(422,'Use a short plain label.')
        if paths is not None:
            # Keep only the named results, and only the exact one the caller received.
            declared=reference_paths(instance['phema'])
            if not isinstance(paths,list) or not paths or len(paths)>32 or any(path not in declared for path in paths):raise HTTPException(422,'Select declared references to save.')
            results={path:(content.get('results') or {}).get(path) for path in paths}
            if any(not isinstance(result,dict) or result.get('status')!='ready' for result in results.values()):raise HTTPException(409,'Only a ready result can be saved.')
            receipt=body.get('receipt')
            if receipt is not None and any((result.get('value') or {}).get('channel_receipt')!=receipt for result in results.values()):
                raise HTTPException(409,'That result is no longer current. Save it again after it reloads.')
            content={**content,'results':results}
        value={**content,**({'references':paths} if paths is not None else {}),**({'label':label.strip()} if label is not None else {}), 'schema':'phemacast:resolved-composition/1', 'phemaId':instance['phema']['id'], 'contentHash':content_hash(instance['phema']), 'parameters':{k:v['default'] for k,v in instance['entry']['design']['params'].items() if 'default' in v}, **({'phemaParameters':opened} if (opened:=phema_parameters(instance)) is not None else {}), 'financialResults':copy.deepcopy(instance['results']), 'status':engine.public(instance)['status'], 'panelTitles':panel_titles(instance), 'capturedAt':time.time()}
        return {'snapshotId':store.snapshot(user['id'],value)}
    if body.get('operation') == 'view':
        try:return store.read(user['id'],body.get('snapshotId'))
        except KeyError as exc:
            missing_snapshot('View Content',body.get('snapshotId'))
            raise HTTPException(404,'Snapshot unavailable.') from exc
    if body.get('sourceMode') == 'snapshot':
        return await restore_snapshot(engine,instance,user,body.get('snapshotId'))
    if body.get('sourceMode') == 'parameters':
        await engine.cancel(instance['id'])
        instance['sourceMode']='parameters';instance['generation']+=1
        engine.jobs[instance['id']]=asyncio.create_task(engine.run(instance,user))
        return {'status':'resolving','sourceMode':'parameters'}
    if instance.get('sourceMode')=='snapshot':raise HTTPException(409,'Switch to parameter mode before refreshing content.')
    refs = body.get('references')
    if not isinstance(refs,list) or not refs or any(r not in reference_paths(instance['phema']) for r in refs):raise HTTPException(422,'Select declared references to refresh.')
    interaction_inputs=None
    if body.get('operation')=='interact':
        from phemacast.core.schema_security import validate_async
        from jsonschema.exceptions import ValidationError
        from phemacast.core.composition import validate_reference
        if len(refs)!=1:raise HTTPException(422,'Interact with one component at a time.')
        reference=reference_paths(instance['phema'])[refs[0]]
        if not reference.get('interaction'):raise HTTPException(422,'Component does not accept interaction.')
        supplied=body.get('inputs')
        try:
            await validate_async(reference['interaction']['inputSchema'], supplied)
            validate_reference({**reference,'inputs':supplied})
        except (ValueError,ValidationError) as exc:raise HTTPException(422,'Interaction inputs do not match the component schema.') from exc
        interaction_inputs={refs[0]:supplied}
    key=start_manual(engine,instance,user,refs,interaction_inputs)
    # The run this ↻ started or joined; `manualRuns` names it for each of its panels once it has ended.
    return {'status':'resolving','references':list(key),'run':instance['_manualRunOf'][key]}


def start_manual(engine, instance, user, refs, interaction_inputs=None):
    """Re-read these panels as ↻ does, ↻-only ones too; returns the coalescing key (its run is `_manualRunOf[key]`)."""
    # Generation can outlive an HTTP/IPC request. Report progress over the
    # existing Browser stream and coalesce repeated clicks while work is active.
    active=instance.setdefault('_manualContentTasks', {})
    key=tuple(sorted(set(refs)))
    if interaction_inputs and key in active:raise HTTPException(409,'This component is still processing its previous interaction.')
    if key not in active:
        # Runs are numbered. When one ends, `manualRuns` says so for each of its panels, so the page can tell
        # the viewer that a ↻ it sent got no new data even though the Terminal accepted it.
        run=instance['_manualRun']=instance.get('_manualRun',0)+1
        instance.setdefault('_manualRunOf',{})[key]=run
        light=bool(interaction_inputs) and light_reads(instance,refs)
        async def generate():
            try:
                if light: await read_light(engine,instance,user,list(refs),interaction_inputs)
                else: await refresh_content(engine,instance,user,references=list(refs),trigger='manual',interaction_inputs=interaction_inputs)
            except asyncio.CancelledError: raise
            except Exception as exc:
                if not light:  # a light read that fails leaves the page's content as it was; its view times it out
                    instance.setdefault('content', {})['error']=type(exc).__name__
                    instance['sequence']+=1
            finally:
                active.pop(key,None)
                instance.setdefault('manualRuns',{}).update(dict.fromkeys(key,run))
                instance['sequence']+=1
        active[key]=asyncio.create_task(generate())
    return key


def phema_parameters(instance):
    """The values the Phema itself was opened with, before its views added their own.

    `parameters` also holds what the Browser's views keep on top, such as a chosen tab or chart range. Opening the
    snapshot asks the Phema's owner for these values instead, so it returns the definition `contentHash` names.
    None when the Phema has no layout parameters to read; New Data Browser then asks with the open form's values.
    """
    try: params=composition(instance['phema'])['presentation']['document']['design']['params']
    except (ValueError,KeyError,TypeError): return None
    if not isinstance(params,dict): return None
    return {k:copy.deepcopy(v['default']) for k,v in params.items() if isinstance(v,dict) and 'default' in v}


def panel_titles(instance):
    # Find layouts names a snapshot's panels as its layout did when it was saved.
    titles={}
    for layout in [instance.get('entry') or {},*(instance.get('nestedLayouts') or {}).values()]:
        for node in ((layout.get('design') or {}).get('layout') or {}).get('children',[]):
            if node.get('referenceId') and isinstance(node.get('title'),str):titles.setdefault(node['referenceId'],node['title'][:120])
    return titles


async def restore_snapshot(engine, instance, user, snapshot_id):
    store=ResolutionStore(engine.store.path.parent/'composition-results.sqlite')
    try: snapshot=store.read(user['id'], snapshot_id)
    except KeyError as exc:
        missing_snapshot('Apply', snapshot_id)
        raise HTTPException(404, 'Snapshot unavailable.') from exc
    if snapshot['phemaId'] != instance['phema']['id'] or snapshot['contentHash'] != content_hash(instance['phema']): raise HTTPException(409, 'Snapshot belongs to another Phema revision.')
    if 'financialResults' not in snapshot: raise HTTPException(422,'Select a complete Browser snapshot.')
    await engine.cancel(instance['id'])
    instance['results']=copy.deepcopy(snapshot['financialResults'])
    instance['status']=snapshot['status']
    instance['content']={**snapshot,'snapshotId':snapshot_id,'sourceMode':'snapshot'}
    instance['sourceMode']='snapshot';instance['sequence']+=1
    return instance['content']


async def panel_sources(engine, instance, user):
    """Each block's source menu ({path: {sources, chosen, schemas}}), and under ':phema' the Phema's default source for
    each schema; a page with no block that reads data asks no directory."""
    from ..source_choice import blocks
    refs = reference_paths(instance['phema']) if instance.get('phema') else {}
    if not blocks(refs):
        return {}
    network = getattr(engine, 'network', None)
    try:
        directory = await network.data_sources(user.get('token', '')) if network else []
    except HTTPException:
        directory = []  # The menus fill in when the Terminal can reach its directory again.
    return menus(directory, refs, instance.get('contentOverrides', {}))


def menus(directory, refs, overrides):
    from ..source_choice import DEFAULT_KEY, block_rows, by_panel, schema_rows
    legacy = by_panel(directory, refs, overrides)
    result = {path: {**legacy.get(path, {'sources': [row for s in entry['schemas'] for row in s['sources']][:20], 'chosen': None}), **entry}
              for path, entry in block_rows(directory, refs, overrides).items()}
    result[DEFAULT_KEY] = schema_rows(directory, refs, overrides)
    return result


async def data_sources(engine, instance, user):
    """The sources this viewer can choose for the Browser's blocks, the current choice, and the per-schema menus."""
    from ..source_choice import blocks, candidates, chosen
    refs = reference_paths(instance['phema']) if instance.get('phema') else {}
    network = getattr(engine, 'network', None)
    try:
        directory = await network.data_sources(user.get('token', '')) if blocks(refs) and network else []
    except HTTPException:
        directory = []  # Sources are listed again when the Terminal can reach its directory.
    listing = candidates(directory, refs)
    overrides = instance.get('contentOverrides', {})
    return {**listing, 'chosen': chosen(overrides, refs), 'byPanel': menus(directory, refs, overrides)}
