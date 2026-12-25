"""One current Plaza connection decision for Phemas whose links are pulse calls."""
import asyncio
import sys
import time
from phemacast.core.composition import composition,walk_compositions,reference_paths
from phemacast.core.composition_permissions import fingerprint
from .edited_pages import edited_from,remember


OWNER='phemacast:owner'
# How long a Phema whose agent Plaza does not list or could not evaluate retries before asking for approval.
UNCONFIRMED_GRACE=120
# A layout's requests wait for its trust check; one that takes this long is written to terminal.log.
SLOW_CHECK=1.0
# How long a check waits for this computer's programs to say which pages they ship (current_page).
CURRENT_PAGE_WAIT=3.0


def unanswered(check,exc=None):
    """What terminal.log says when a check got no decision: the site gateway refusing at one of its limits is not
    Plaza failing to answer."""
    from .public_transport import site_refusal
    busy=site_refusal(getattr(exc,'response',None))
    return ('the site was busy (its '+busy['limit']+' limit) during the '+check+' check; retrying.' if busy
            else 'Plaza did not answer the '+check+' check; retrying.')


async def owner_accepted(phema,rows,user,authority,why=None,origin=None):
    """The Phema's owner, as Plaza decides it for this viewer now.

    A Phema's own owner record (stamp version 2) is signed by Plaza for the
    account that owns it; Plaza says whether it is genuine and whether this
    viewer trusts that account now: their own, the Plaza owner for an approved
    Terminal, or an account they trust. The record must name this Phema, or the
    `origin` the viewer edited it from here (edited_pages). Older stamps
    (version 1) are proved by an agent the owner registered.
    """
    stamp=composition(phema).get('extensions',{}).get(OWNER) or {}
    if stamp.get('version')!=2:return owner_trusted(phema,rows,user['id'])
    record=stamp.get('record')
    if not isinstance(record,dict) or record.get('subject')!=(origin or phema.get('id')):return False
    try:decision=await authority.owner(user['token'],record)
    except Exception as exc:
        if why is not None:why.append(exc)
        # An unanswered check never trusts. Plaza refusing is a 'no'; Plaza not answering is None, not a decision.
        return False if getattr(exc,'status_code',500)<500 else None
    return decision.get('valid') is True and decision.get('trusted') is True and decision.get('account')==record.get('account')


def owner_trusted(phema,rows,viewer):
    """The Phema's own owner is the viewer, or an account Plaza trusts for them.

    An App Consultant names the owner in the composition, with an agent whose
    Plaza-verified registrant is that account; the claim counts only when that
    agent's decision for this viewer says so. The name survives the Terminal's
    entry round trip, which resets the Phema's top-level owner. A Phema naming
    the viewer as owner gets no more than before: each agent it calls is still
    checked.
    """
    stamp=composition(phema).get('extensions',{}).get(OWNER) or {}
    account=stamp.get('account') if stamp.get('version')==1 else None
    if viewer and (account==viewer or not account and phema.get('owner')==viewer):return True
    if not account:return False
    matches=[row for row in rows if row['id']==stamp.get('agent')]
    return (len(matches)==1 and matches[0].get('_plazaOwner')==account
            and matches[0].get('_plazaTrusted') is True and matches[0].get('_plazaViewer')==viewer)


def local_agents(network):
    """Agent ids of the local resources running on this computer now.

    A program on this computer is never on Plaza: being on this computer is its trust, and
    `Network.require_trusted` checks it is still running on every call.
    """
    clients=getattr(network,'local_clients',None)
    return {'local-'+row['id'] for row in clients.discovery.resources()} if clients else set()


# The agent id of every program on this computer: 'local-' and the id it announces (phemacast/network/configure.py).
LOCAL_RESOURCE='local-resource-'


def stopped_local(network,agents,phema=None):
    """{agent id: what to do} for the programs on this computer among `agents`, which the page `phema` calls, that
    discovery does not list now.

    Plaza never lists a program on this computer, so one that stopped is not Plaza's to retry or refuse: its panels say
    it is not answering, by the name this Terminal last saw, or what that page is missing here (local_resources.
    not_answering), until it runs again. A Terminal that uses no local resources leaves such an id to Plaza, as before.
    """
    if not getattr(network,'local_clients',None):return {}
    from .local_resources import not_answering
    running=local_agents(network)
    return {agent:not_answering(network,agent,phema) for agent in sorted(agents)
            if isinstance(agent,str) and agent.startswith(LOCAL_RESOURCE) and agent not in running}


def stopped_names(network,agents,phema=None):
    """{agent id: its component's names in each language} for the programs among `agents` whose sentence for the page
    `phema` names a component (local_resources.component_names), so the window shows that name in its own language;
    None for none."""
    from .local_resources import component_names
    return {agent:names for agent in agents if (names:=component_names(network,agent,phema))} or None


async def current_page(network,phema):
    """The page a program on this computer that this Terminal sees ships now under this Phema's id, as the window offers
    it ({'name', 'key' (its key in this Terminal's Phema library), 'revision'}), or None. Read from each program's
    description (its Phemas' summaries), never its Phemas.

    A page kept earlier can name a program this Terminal can't see: one installed again since, or one another
    MAS Manager runs. Its panels then offer the current page instead of saying to start the
    program again. Another computer's program is left out: a page from this computer is kept as 'local:<id>'
    (phema_library.local_offers), and that is the key the window updates.
    """
    clients=getattr(network,'local_clients',None)
    phema_id=phema.get('id') if isinstance(phema,dict) else None
    if not clients or not isinstance(phema_id,str) or not phema_id:return None
    rows=[row for row in clients.discovery.resources() if not (row.get('paired') or row.get('relay') or row.get('foreign'))]
    if not rows:return None
    # Descriptions are kept for a minute (LocalClients.describe); one program slow to answer holds the check no longer
    # than CURRENT_PAGE_WAIT, and is left out.
    tasks=[asyncio.ensure_future(clients.describe(row['id'])) for row in rows]
    done,pending=await asyncio.wait(tasks,timeout=CURRENT_PAGE_WAIT)
    for task in pending:task.cancel()
    for row,task in zip(rows,tasks):
        if task not in done or task.exception() is not None:continue
        value=task.result()
        if not isinstance(value,dict):continue
        for item in value.get('phemas') or []:
            if not isinstance(item,dict) or item.get('id')!=phema_id:continue
            try:revision=max(1,int(item.get('revision') or 1))
            except (TypeError,ValueError):revision=1
            name=value.get('name') or row.get('name')
            return {'name':name.strip()[:80] if isinstance(name,str) else '','key':'local:'+phema_id,'revision':revision}
    return None


def behaviour(phema):
    """What a Phema shows and calls: its identity, inputs and composition, without envelope fields.

    A reopened Browser keeps a trimmed copy that drops Plaza envelope fields (address, tags, empty section
    descriptions); none of them changes what the Phema shows or calls.
    """
    from prompits.core.capabilities import digest
    keys=('id','name','description','owner','input_schema','resolution_mode')
    return digest({**{k:phema.get(k) for k in keys},
                   'content':[section.get('content') for section in phema.get('sections') or [] if isinstance(section,dict)]})


async def bundled(network,user,phema):
    """The Phema is one this Terminal package ships (`seed_phemas`), as this computer's local resources bind it.

    A bundled Phema has no owner record: it comes with the Terminal the viewer runs, so it counts as their own.
    It must match the shipped definition exactly; any change makes it an ordinary Phema again.
    """
    from phemacast.core.composition import validate_composition
    from .phema_library import seeds
    from .local_view_needs import bound
    directory=await network.local_entries(user.get('token','')) if getattr(network,'local_clients',None) else []
    target=behaviour(phema)
    for seed in seeds():
        try:candidate=validate_composition(bound(seed['phema'],directory))
        except (ValueError,TypeError,KeyError):continue
        if behaviour(candidate)==target:return True
    return False


async def component_pages(network,phema,agents,missed=None):
    """(exact, newer): what the local resources in `agents` ship now (their descriptors' Phemas), as they serve them.

    `exact` is True when one ships this Phema exactly. A component's own page, such as Retis MAS Manager's, counts as
    the viewer's own: it comes from a program the viewer runs on this computer. Any change makes it an ordinary Phema
    again. Otherwise `newer` names the component that ships another revision of the same page (the same Phema id),
    for the viewer to take: {'name', 'key' (its key in this Terminal's Phema library), 'revision'}. A window keeps its
    copy of a page when the component updates, so an older copy is no longer the component's page.

    `missed`, when given ({}), collects the programs among `agents` whose pages could not be read now, each with why
    (unread): one restarting, as when Retis MAS Manager updates its components, says nothing about the page (2026-12-11).
    """
    clients=getattr(network,'local_clients',None)
    if not clients:return False,None
    target,newer=behaviour(phema),None
    names={row['id']:row.get('name') for row in clients.discovery.resources()}
    # A paired computer's component keeps its Phemas under that computer (phema_library.local_offers).
    rows=clients.discovery.resources()
    paired={row['id']:row.get('paired') or row['relay'] for row in rows if row.get('paired') or row.get('relay')}
    # Another account's component, shared through Plaza (network.keep_relays): its Phemas are never the viewer's own.
    foreign={row['id'] for row in rows if row.get('foreign')}
    for agent in sorted(agents):
        local_id=agent.removeprefix('local-')
        if local_id in foreign:continue
        try:described=await clients.describe(local_id)
        except Exception as exc:
            if missed is not None and (why:=unread(exc)):missed.setdefault(agent,why)
            continue
        for item in described.get('phemas') or []:
            try:value=(await clients.phema(local_id,item['id']))['phema']
            except Exception as exc:
                if missed is not None and (why:=unread(exc)):missed.setdefault(agent,why)
                continue
            if behaviour(value)==target:return True,None
            if newer is None and isinstance(phema.get('id'),str) and value.get('id')==phema['id'] and isinstance(item.get('id'),str):
                try:revision=max(1,int(item.get('revision') or 1))
                except (TypeError,ValueError):revision=1
                name=names.get(local_id)
                key='local:'+(paired[local_id]+':' if local_id in paired else '')+item['id']
                newer={'name':name.strip()[:80] if isinstance(name,str) else '','key':key,'revision':revision}
    return False,newer


def unread(exc):
    """Why a program's description or page could not be read now, or None for an answer that is a 'no'.

    Not a 'no': it did not answer (Unreachable, 503), it is off discovery's list or changing its pages (404), it has had
    its requests for this minute (429), or it failed (5xx). A program can drop off the list between the two reads while the
    computer is busy; that 404 counted as 'Plaza does not trust its owner', which stops a scheduled run for good (four
    downloads on 2026-12-23). A page its next description no longer names is a 'no' again. A refusal (401, 403) and a
    different program at its address (409) stay one.
    """
    status=getattr(exc,'status_code',None)
    if not isinstance(status,int) or not (status in (404,429) or status>=500):return None
    return ' '.join(f"{status} {getattr(exc,'detail','')}".split())[:160]


async def shipped(network,phema,agents):
    """The Phema is exactly one that a local resource it calls ships, as that resource serves it now."""
    return (await component_pages(network,phema,agents))[0]


class NativeTrust:
    def __init__(self,network,store=None):
        self.network,self.store=network,store
        # A 'not trusted' answer is remembered for 10 seconds per viewer, window and Phema.
        self.declined={}
        # When Plaza first could not confirm an agent of a Phema, per viewer, window and Phema.
        self.waiting={}
        self.logged={}
        # The refusal last written to terminal.log for each viewer, window and Phema: written once until it changes.
        self.said={}
        # A newer copy of a refused page that a component on this computer ships, kept as long as the refusal.
        self.newer={}

    @staticmethod
    def unconfirmed(user):
        # Not trusted, and not remembered either: the next request asks Plaza again.
        user['_nativeTrustUnconfirmed']=True
        return user

    def decline(self,key,user,newer=None):
        if len(self.declined)>=256:
            self.declined={k:v for k,v in self.declined.items() if v>time.time()}
            self.newer={k:v for k,v in self.newer.items() if k in self.declined}
        self.declined[key]=time.time()+10
        user['_nativeTrustNewer']=newer or None
        if newer:self.newer[key]=newer
        else:self.newer.pop(key,None)
        return user

    def pending(self,key,user):
        """Plaza does not list an agent now, or could not evaluate it: not a 'no'.

        After Plaza or this Terminal was briefly unreachable, an agent is listed again only with its next
        heartbeat. Until then the layout retries; one still unconfirmed after UNCONFIRMED_GRACE of checks asks for
        approval, and keeps asking until Plaza lists the agent again. A layout not checked for 30 seconds starts over.
        """
        now=time.time()
        if len(self.waiting)>=256:self.waiting={k:v for k,v in self.waiting.items() if now-v[1]<30}
        first,last=self.waiting.get(key,(now,now))
        if now-last>30:first=now
        self.waiting[key]=(first,now)
        return None if now-first>=UNCONFIRMED_GRACE else self.unconfirmed(user)

    def log(self,key,phema,outcome,detail):
        """One terminal.log line per outcome a minute for each viewer, window and Phema, so a report shows it.

        A refusal is written once until the answer changes: an approved layout whose agents Plaza
        does not trust is checked on every request, and its refusal said nothing new each minute."""
        now=time.time()
        if outcome=='declined':
            if self.said.get(key)==detail:return
            if len(self.said)>=512:self.said={}
            self.said[key]=detail
        elif outcome in ('unlisted','unanswered','not-answering'):self.said.pop(key,None)
        if outcome!='declined' and now-self.logged.get((key,outcome),0)<60:return
        if len(self.logged)>=512:self.logged={k:v for k,v in self.logged.items() if now-v<60}
        self.logged[(key,outcome)]=now
        name=str((phema or {}).get('name') or (phema or {}).get('id') or 'layout')[:120]
        level='INFO:    ' if outcome=='declined' else 'WARNING: '
        print(time.strftime('%Y-%m-%d %H:%M:%S%z')+' '+level+' Plaza trust: '+name+' — '+detail,file=sys.stderr,flush=True)

    async def apply(self,user,phema,*,force=False):
        """Plaza's current decision for this viewer and Phema. Requests wait for it, so a slow one is logged."""
        started,steps=time.monotonic(),{}
        try:return await self._check(user,phema,force,steps)
        finally:
            took=time.monotonic()-started
            if phema and took>=SLOW_CHECK:self.slow(user,phema,took,steps)

    def slow(self,user,phema,took,steps):
        """One terminal.log line a minute per viewer, window and Phema: how long Plaza's answers took."""
        key=(user['id'],user.get('terminalWindow',''),fingerprint(phema))
        parts=[name+' '+format(steps[step],'.1f')+' s' for step,name in (('owner','owner check'),('agents','agent check'),
               ('pages','component page check'),('bundled','Terminal page check')) if step in steps]
        self.log(key,phema,'slow','checking Plaza before its requests took '+format(took,'.1f')+' s'
                 +(' ('+', '.join(parts)+')' if parts else '')+'; the requests waited for it.')

    async def edit(self,user,before,change):
        """Run `change`, an edit of the page `before` in this window, and remember the edited page when `before` opened
        without asking and the edit gave it nothing new to do. `change` answers (its result, the page now); this
        answers (that result, whether the page now is one remembered here)."""
        await self.apply(user,before)
        proof=user.get('_nativeTrust')
        result,after=await change()
        if self.store is None:return result,False
        if proof:remember(self.store,user['id'],before,after,proof.get('shipped'))
        return result,edited_from(self.store,user['id'],after) is not None

    async def _check(self,user,phema,force,steps):
        proof=user.get('_nativeTrust') or {}
        if not force and phema and proof.get('actor')==user['id'] and proof.get('window')==user.get('terminalWindow','') and proof.get('fingerprint')==fingerprint(phema) and proof.get('expires',0)>time.time():return user
        user['_nativeTrust']=None
        user.pop('_nativeTrustUnconfirmed',None)
        # Set, never removed: a browser process merges each call's viewer into the one it keeps.
        user['_nativeTrustNewer']=None
        # The same: the programs on this computer the Phema calls that are not answering (stopped_local), and the names
        # of the components their sentences name (stopped_names).
        user['_nativeTrustNotAnswering']=None
        user['_nativeTrustNames']=None
        if not phema:return user
        key=(user['id'],user.get('terminalWindow',''),fingerprint(phema))
        if not force and self.declined.get(key,0)>time.time():
            if self.newer.get(key):user['_nativeTrustNewer']=self.newer[key]
            return user
        refs=[]
        for _,current in walk_compositions(phema):
            node=composition(current)
            if node.get('presentation',{}).get('document',{}).get('design',{}).get('dataRequirements'):return user
            refs.extend(reference_paths(current).values())
        # A panel calling a program on this computer that stopped says so, also in a layout the viewer approved.
        stopped=stopped_local(self.network,{a for r in refs if isinstance(a:=r['target'].get('agentId'),str)},phema)
        # A page kept earlier that names a program this Terminal can't see, while a program it sees ships the same page:
        # its panels offer that page instead of saying to start the program again. A program last
        # seen on another computer keeps its own advice.
        newer=await current_page(self.network,phema) if stopped else None
        if newer:
            from .local_resources import newer_page
            last=self.network.local_clients.last_known
            stopped={agent:said if (last(agent.removeprefix('local-')) or {}).get('computer') else newer_page(newer)
                     for agent,said in stopped.items()}
            user['_nativeTrustNewer']=newer
        if stopped:user['_nativeTrustNotAnswering']=stopped;user['_nativeTrustNames']=stopped_names(self.network,stopped,phema)
        # Plaza's current decision covers every pulse call, operation-bound or ordinary.
        if not refs or any(r.get('kind')!='pulse' for r in refs):return user
        if stopped:
            # Not Plaza's to decide, so Plaza is not asked, and not a 'no': nothing is remembered, and the first check
            # after the program answers again decides as usual.
            self.declined.pop(key,None);self.waiting.pop(key,None);self.newer.pop(key,None)
            self.log(key,phema,'not-answering','the program on this computer it calls is not answering ('+', '.join(stopped)
                     +('); '+(newer['name'] or 'a program on this computer')+' ships the current version of the page, which its'
                       ' panels offer.' if newer else '); its panels say to start it again in Retis MAS Manager.')
                     +' Plaza is not asked: it never lists programs on this computer.')
            return user
        from prompits.core.plaza_directory_trust import PlazaDirectoryTrust
        # The Terminal's shared lookup reuses each account's Plaza answer for 10 seconds. Every answer is about one agent.
        authority=getattr(self.network,'plaza_trust',None) or PlazaDirectoryTrust(self.network.plaza,self.network.client,narrowed=True)
        # A Phema's own owner record is one small question to Plaza. An owner this
        # viewer does not trust declines before the whole directory is read, so its
        # panels ask for approval at once instead of first appearing to load.
        owner=composition(phema).get('extensions',{}).get(OWNER) or {}
        recorded=owner.get('version')==2
        if recorded:
            # A record that names another page: a copy the viewer edited here that does only what that page does counts
            # as that page (edited_pages); any other is refused.
            record=owner.get('record')
            other=isinstance(record,dict) and record.get('subject')!=phema.get('id')
            origin=(edited_from(self.store,user['id'],phema) or {}).get('origin') if other else None
            began=time.monotonic()
            why=[]
            try:accepted=await owner_accepted(phema,(),user,authority,why,origin)
            finally:steps['owner']=time.monotonic()-began
            if accepted is None:
                self.log(key,phema,'unanswered',unanswered('owner',why[-1] if why else None))
                return self.unconfirmed(user)
            if not accepted:
                self.log(key,phema,'declined','Plaza does not trust its owner for this account; it asks for approval.')
                return self.decline(key,user)
        # A local resource on this computer is trusted by being here; Plaza decides every other agent.
        local=local_agents(self.network)
        # An agent the viewer chooses ({"$param": …}) is checked when the reference runs (require_trusted).
        agents=sorted({a for r in refs if isinstance(a:=r['target'].get('agentId'),str)}-local)
        # Only an older owner stamp (version 1) is proved by an agent Plaza lists.
        stamp=composition(phema).get('extensions',{}).get(OWNER) or {}
        stamped=stamp.get('version')==1
        # Plaza is asked about exactly these agents, by their ids in one search; never its whole directory.
        named=sorted({*agents,*([stamp['agent']] if stamped and isinstance(stamp.get('agent'),str) and stamp['agent'] else [])})
        began=time.monotonic()
        try:
            try:rows=await authority.decisions(user['token'],named) if named else []
            finally:steps['agents']=time.monotonic()-began
        except Exception as exc:
            if getattr(exc,'status_code',500)<500:raise
            self.log(key,phema,'unanswered',unanswered('agent',exc))
            return self.unconfirmed(user)
        for pub in agents:
            matches=[row for row in rows if row['id']==pub]
            # Plaza not listing an agent now, or not able to evaluate it, is not Plaza saying no.
            if not matches or len(matches)==1 and matches[0].get('_plazaEvaluated') is False:
                if self.pending(key,user) is not None:
                    self.log(key,phema,'unlisted','Plaza '+('does not list agent ' if not matches else 'could not check agent ')+pub+' now; retrying.')
                    return user
                self.log(key,phema,'declined','Plaza still '+('does not list agent ' if not matches else 'could not check agent ')+pub+'; it asks for approval.')
                return self.decline(key,user)
            if (len(matches)!=1 or matches[0].get('_plazaTrusted') is not True
                    or matches[0].get('_plazaViewer') != user['id']):
                self.waiting.pop(key,None)
                self.log(key,phema,'declined','Plaza does not trust agent '+pub+' for this account; it asks for approval.')
                return self.decline(key,user)
        shipped=False
        if not recorded and not owner_trusted(phema,rows,user['id']):
            # A copy the viewer edited here of a page that came with this Terminal or a program on this computer.
            shipped=(edited_from(self.store,user['id'],phema) or {}).get('shipped') is True
        if not recorded and not shipped and not owner_trusted(phema,rows,user['id']):
            # The pages of the local resources it calls; a link whose agent the viewer chooses may reach any of them.
            named={a for r in refs if isinstance(a:=r['target'].get('agentId'),str)}
            chosen=any(not isinstance(r['target'].get('agentId'),str) for r in refs)
            # Asked first: a component's own page is decided by the programs on this computer alone. Whether the
            # Terminal ships it (bundled) reads local_entries, which also looks again at what other computers share
            # through Plaza, so a slow Plaza held Local Chat's own page for up to 30 s (O12, walk round 9). The
            # decision is the same either way: its own when a component ships it exactly or the Terminal ships it.
            began,missed=time.monotonic(),{}
            try:exact,newer=await component_pages(self.network,phema,local&named|(local if chosen else set()),missed)
            finally:steps['pages']=time.monotonic()-began
            if not exact:
                began=time.monotonic()
                try:exact=await bundled(self.network,user,phema)
                finally:steps['bundled']=time.monotonic()-began
            if not exact and missed and not newer:
                # The page of a program it calls could not be read now: restarting, as when Retis MAS Manager updates
                # its components (LatestPrice at 13:51 on 2026-12-11), or too busy. Not a 'no', and nothing is remembered:
                # its panels say it is not answering, a scheduled run waits for it, and the next check decides as usual.
                from .local_resources import not_answering
                self.declined.pop(key,None);self.waiting.pop(key,None);self.newer.pop(key,None)
                user['_nativeTrustNotAnswering']={agent:not_answering(self.network,agent,phema) for agent in missed}
                user['_nativeTrustNames']=stopped_names(self.network,missed,phema)
                self.log(key,phema,'not-answering','the program on this computer it calls did not answer while its page was'
                         ' checked ('+', '.join(missed)+'); its panels say so until it answers. Plaza is not asked: it never'
                         ' lists programs on this computer. What it got: '+'; '.join(dict.fromkeys(missed.values())))
                return user
            if not exact:
                self.log(key,phema,'declined','an earlier version of the page '+(newer['name'] or 'a program on this computer')
                         +' ships now; it asks for approval or an update.' if newer else
                         'Plaza does not trust its owner for this account; it asks for approval.')
                return self.decline(key,user,newer)
            shipped=True
        self.declined.pop(key,None);self.waiting.pop(key,None);self.said.pop(key,None);self.newer.pop(key,None)
        user['_nativeTrust']={'actor':user['id'],'window':user.get('terminalWindow',''),
                              'fingerprint':fingerprint(phema),'expires':time.time()+15,'shipped':shipped}
        return user
