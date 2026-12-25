"""Private stdio worker. Inherits Terminal authority; never registers on Plaza."""

# OBSOLETE BUSINESS BRANCHES — remove after their owning-agent cutovers.
# Keep only generic container/transport primitives; do not extend domain branches.
# See BUSINESS_LOGIC_OBSOLETE.json. This marker does not retire live routes.
import time
STARTED, STARTED_AT = time.perf_counter(), time.time()  # before the other imports, which startup() times
import asyncio
import json
import logging
import os
import sys
import secrets
import traceback
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi import HTTPException
from starlette.requests import Request

from ..network import Network
from ..store import Store
from .engine import BrowserEngine

IMPORTED = time.perf_counter()


def startup(received):
    """Seconds this worker took until its Terminal's first message came, for the Browser start line in terminal.log
    (processes.log_start). None where no Terminal started a process for it: the iPad app runs its workers in its own."""
    try:
        spawned = float(os.environ['RETIS_BROWSER_SPAWNED_AT'])
    except (KeyError, ValueError):
        return None
    return {'python': max(0.0, STARTED_AT - spawned), 'imports': IMPORTED - STARTED, 'waited': max(0.0, received - IMPORTED)}


def network_error(message):
    """The Terminal's answer to a network request, as the error it raised there."""
    error=HTTPException(message.get('status',502),message['error'])
    error.stop_fallback=message.get('stopFallback',False)
    from phemacast.core.composition_resolution import DECLARED_FAILURES
    if message.get('failureCategory') in DECLARED_FAILURES:error.failure_category=message['failureCategory']
    return error


def log_to_terminal(stream=None):
    """This worker's warnings in terminal.log as the Terminal writes its own (scripts/serve_data_terminal.py): the
    time, then the level. The worker shares the Terminal's stderr, so a panel's failure ('Reference … failed') has a
    time and a level, and the problem report keeps it."""
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s:  %(message)s', '%Y-%m-%d %H:%M:%S%z'))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.WARNING)


class TerminalNetwork(Network):
    def __init__(self,plaza,registration,client,rpc):
        super().__init__(plaza,registration,client);self.rpc=rpc
    async def directory(self,token='',force=False,**options):
        # One narrowed lookup, made by the Terminal under this window's account (browser/broker.py).
        return await self.rpc('directory',{'force':bool(force),**options})
    async def local_entries(self,token=''):
        return await self.rpc('local_entries',{})
    async def schema_query(self,request,token=''):
        return await self.rpc('schema_query',{'request':request})
    async def execute(self, agent, name, parameters, user, store):
        # All network invocation stays behind the parent's closed, reviewed
        # transport. Inheriting Network.execute would bypass that boundary.
        return await self.rpc('execute', {'agent':agent,'name':name,'parameters':parameters})

    async def native_authority(self):
        return await self.rpc('native_authority',{})
    async def resolve_reference(self,reference,inputs,user,store):
        # The page's own limit for this reference decides (composition_resolution), a moment before this wait ends.
        return await self.rpc('resolve_reference',{'reference':reference,'inputs':inputs},reference_seconds(reference))


RPC_SECONDS=120
REFERENCE_SECONDS=240  # the longest a page may allow one reference (phemacast.core.composition)


def reference_seconds(reference):
    """How long to wait for one reference: as long as its page allows (`timeoutSeconds`, 240 s at most), and a little
    more; never less than any other call."""
    allowed=reference.get('timeoutSeconds') if isinstance(reference,dict) else None
    return max(RPC_SECONDS,min(REFERENCE_SECONDS,allowed)+5) if type(allowed) in (int,float) else RPC_SECONDS


async def main():
    engine = None
    client = None
    registration = None
    user = {}
    tasks = set()
    network_pending={}
    async def rpc(method,args,seconds=RPC_SECONDS):
        id=secrets.token_hex(16);future=asyncio.get_running_loop().create_future();network_pending[id]=future
        try:
            print(json.dumps({'networkRequestId':id,'method':method,'args':args},allow_nan=False),flush=True)
            return await asyncio.wait_for(future,seconds)
        except (asyncio.CancelledError, TimeoutError):
            print(json.dumps({'cancelNetworkRequestId':id}),flush=True)
            raise
        finally:network_pending.pop(id,None)


    async def dispatch(message, received):
        nonlocal engine, client, registration
        started = None
        try:
            if message['operation'] == 'initialize':
                started, step = startup(received), time.perf_counter()
                # What the Terminal found out about this page and its own files just before it started this worker.
                from phemacast.core.schema_security import remember
                from ..build_identity import use_base_hash
                remember(message.get('validated'))
                use_base_hash(message.get('baseHash'))
                registration = SimpleNamespace(**message['registration'])
                from prompits.core import tls
                client = tls.async_client(timeout=40, trust_env=True)  # Plaza and agents, at the process's level
                engine = BrowserEngine(Store(Path(message['stateDir'])), TerminalNetwork(message['plaza'], registration, client,rpc))
                engine.terminal_window = message['user'].get('terminalWindow','')
                if started is not None:
                    started['store'], step = time.perf_counter() - step, time.perf_counter()
            else:
                registration.__dict__.update(message['registration'])
            user.update(message['user'])
            if engine:
                for instance in engine.instances.values():instance['_nativeTrustUser']=dict(user)
            if message['operation']=='native-snapshot':
                instance=engine.owned(message['mount'],user)
                print(json.dumps({'requestId':message['requestId'],'result':engine.public(instance)},allow_nan=False),flush=True)
                return
            if message['operation']=='native-content':
                from phemacast.core.composition import content_hash,reference_paths
                value=message['body'];instance=engine.owned(message['mount'],user)
                if (instance['generation']!=value['generation'] or content_hash(instance['phema'])!=value['phemaDigest']
                        or value['reference'] not in reference_paths(instance['phema'])):
                    raise HTTPException(409,'Native result belongs to a different mounted revision.')
                instance.setdefault('content',{}).setdefault('results',{})[value['reference']]={
                    'status':'ready','value':value['value'],'sourceMode':'parameters'}
                instance['sequence']+=1
                print(json.dumps({'requestId':message['requestId'],'result':{'updated':True}},allow_nan=False),flush=True)
                return
            body = json.dumps(message.get('body') or {}).encode()
            async def receive():
                return {'type':'http.request','body':body,'more_body':False}
            request = Request({'type':'http','method':message['method'],'headers':[]}, receive)
            result = await engine.route(message.get('rest',''),request,user)
            if started is not None:
                result = {**result, 'startup': {**started, 'page': time.perf_counter() - step}}
            response = {'requestId':message['requestId'],'result':result}
        except HTTPException as error:
            response = {'requestId':message['requestId'],'error':error.detail,'status':error.status_code}
        except Exception as error:
            # Keep diagnostics in the Terminal service log, without exception
            # values or frame locals that could contain session/vendor secrets.
            print('Browser worker error: '+type(error).__name__+'\n'+''.join(traceback.format_tb(error.__traceback__)),file=sys.stderr,flush=True)
            response = {'requestId':message['requestId'],'error':'Browser worker operation failed.','status':502}
        print(json.dumps(response,allow_nan=False),flush=True)

    try:
        while True:
            line = await asyncio.to_thread(sys.stdin.buffer.readline)
            if not line:
                break  # Parent exited: release all work without an agent lease.
            message = json.loads(line)
            if 'networkRequestId' in message:
                future=network_pending.get(message['networkRequestId'])
                if future and not future.done():
                    if 'error' in message:future.set_exception(network_error(message))
                    else:future.set_result(message['result'])
                continue
            task = asyncio.create_task(dispatch(message, time.perf_counter()))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        if engine:
            await engine.close_all()
        if client:
            await client.aclose()


if __name__ == '__main__':
    log_to_terminal()
    asyncio.run(main())
