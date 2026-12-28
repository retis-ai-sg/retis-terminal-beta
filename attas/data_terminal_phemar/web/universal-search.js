/** Universal search in the Terminal's command bar (LSEG Workspace gaps 1-4; Alvin, 2026-12-08).
 *
 * One box finds everything: pages, instruments, agents, saved workspaces, recent items and actions, grouped by kind.
 * The Terminal only asks and lists. Each agent that offers `universal_search` answers its own kinds through this
 * Terminal (/api/search: pages from the App Consultant, instruments from the Data Consultant, ...); Plaza's directory
 * answers agents by name (/api/search/directory, narrowed and capped there); recent items are this account's, kept by
 * this Terminal (/api/search/recent); workspaces and actions are this window's own. Every kind still on its way shows
 * its waiting seconds where its rows go.
 *
 * - A page's short code (gap 2) is one of its owner's search terms: typing it ranks that page first, and Enter opens it.
 * - An item result, such as an instrument (gap 3), offers the pages that take its kind as input (asked of the same
 *   agents with `takes`); Enter opens the first, Tab moves to the list, and the page opens already set to it.
 * - The highlighted result shows its owner's labelled fields beside the list (gap 4); the Terminal draws them without
 *   knowing what they mean.
 * - Recently opened items are part of search: Down in an empty box lists them, and typing finds them.
 * - The highlight is an item, not a row number: rows that arrive later, above it or better than it,
 *   leave it where the person sees it, and Enter opens what is highlighted as it is pressed, at once.
 * - While the pointer is on the list, the row under it stays where it is as later groups fill in above it, so a click
 *   opens what the person aimed at (#716).
 * - A place that didn't answer (an owner, Plaza's directory, the list of owners itself) says so beside the results, by
 *   its name and with a Retry that asks only that place again; the others' results still show.
 */
const KINDS=['page','instrument','agent','workspace','recent','action'];
const KIND_WORDS={instrument:'Instrument',page:'Page',agent:'Agent',workspace:'Workspace'};
const TITLES={page:'Pages',instrument:'Instruments',agent:'Agents',workspace:'Workspaces',recent:'Recent',action:'Actions'};
// Kinds that are things a page can open on; the others open themselves.
const SELF=new Set(['page','agent','workspace','action']);
// An agent's fields as Plaza's directory gives them (universal_search.py), in the viewer's words (#717): its kind and
// whether it is online; where it runs is translated only when it is this computer.
const AGENT_WORDS={DataSource:'Data source',Consultant:'Consultant',Agent:'Agent',Pulser:'Pulser',online:'Online',offline:'Offline'};
// The places search asks besides the owners, as a group's pending and failed entries name them.
const DIRECTORY='#directory',OWNERS='#owners';
const SIDE_BY_SIDE=600,STACK_BELOW=360;  // widths (px) for results beside their preview, and for results over it
// The kinds whose headings are held from the start of a search (#716, Alvin's choice (b)): their owners may answer
// after the groups below them, so each keeps its place, with its waiting seconds, until its owners have answered.
const HELD=['page','instrument','agent'];
const DEBOUNCE_MS=180,AGENTS_TTL_MS=60000,OPEN_IN_TTL_MS=60000,SHOWN=8,RECENT_SHOWN=8,SUBMIT_WAIT_MS=6000;
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fold=value=>String(value??'').normalize('NFKC').toLocaleLowerCase().split(/\s+/).filter(Boolean).join(' ');

/** How well `query` matches, as phemacast.core.universal_search.score ranks it: a code typed exactly first. */
export function score(query,title,{codes=[],keywords=[],also=[]}={}){
 const wanted=fold(query);if(!wanted)return 1;
 const name=fold(title),code=codes.map(fold),words=keywords.map(fold).filter(Boolean),extra=also.map(fold).join(' ');
 if(code.includes(wanted))return 100;
 if(name===wanted)return 90;
 if(name.startsWith(wanted))return 80;
 const hay=[name,...words];
 if(hay.some(text=>text.split(' ').some(part=>part.startsWith(wanted))))return 70;
 if(code.some(c=>c.startsWith(wanted)))return 60;
 const tokens=wanted.split(' '),inHay=hay.join(' ');
 if(tokens.every(token=>[inHay,...code,extra].join(' ').includes(token)))return tokens.every(token=>inHay.includes(token))?40:20;
 return 0;
}

/** The value a page takes for an item, as its `takes` entry says: the item, its symbol as text, a list holding its
 * symbol, or a list holding the item. */
export function itemValue(item,take){
 return take?.as==='symbol'?item?.symbol:take?.as==='symbols'?[item?.symbol]:take?.as==='list'?[item]:item;
}

function stylesheet(){
 if(document.querySelector('link[data-universal-search-style]'))return;
 const link=document.createElement('link');link.rel='stylesheet';link.href=new URL('./universal-search.css',import.meta.url).href;
 link.dataset.universalSearchStyle='true';document.head.append(link);
}

/** Search the command bar `input` (a selector: the field may be drawn again at any time). `workspaces()` lists this
 * window's saved workspaces ({id,name,current}); `actions()` its commands ({id,title,keywords}), run as the same
 * data-action a click runs. `openPage({key,parameters,from,name})` opens a library page (`from`: the owner that answered it); `openAgent({id,name})` an agent's
 * workspaces; `fallback(query)` what Enter does with nothing chosen. Returns {submit(query), open(), close()}. */
export function installUniversalSearch({request,text=x=>x,input='#command',workspaces=()=>[],actions=()=>[],openPage,openAgent,
 fallback=()=>{},notice=()=>{},language=()=>document.documentElement.lang||'en',after=()=>{}}){
 // `held` names the highlighted item (its group and id), so a redraw finds it again wherever later rows put it; `deciding`
 // is true while Enter waits for owners that had not answered when it was pressed.
 let panel=null,serial=0,timer=null,tick=null,agents=null,recents=null,highlight=-1,held=null,moved=false,deciding=false,query='',status='',quiet=false;
 // `listing` is true while the list of owners is still on its way (#717): nothing has been asked yet, so the list says it
 // is searching, never "No matches".
 let listing=false,listingSince=0;
 // The rows as last drawn, so a redraw finds the row under the pointer again by its item (#716).
 let drawn=[];
 // The last Enter or choice, while it waits for owners or for the pages that open its item: Esc, new text, closing the
 // list, another Enter or another choice cancels it, and nothing opens for it later. Only the last one opens anything.
 let entering=null;
 const cancelWaiting=()=>{if(entering){entering.cancelled=true;entering=null;}};
 const begin=()=>{cancelWaiting();return entering={cancelled:false};};
 const done=mine=>{if(entering===mine)entering=null;};
 const groups=new Map(),openIn=new Map();
 const field=()=>document.querySelector(input);

 // A group's `failed` holds each place that didn't answer for it: {name, reason}.
 const fresh=()=>({results:[],pending:new Map(),failed:new Map(),note:''});
 function reset(){groups.clear();for(const kind of KINDS)groups.set(kind,fresh());highlight=-1;held=null;moved=false;status='';}
 function group(kind){if(!groups.has(kind))groups.set(kind,fresh());return groups.get(kind);}
 function add(kind,rows){
  const g=group(kind),seen=new Set(g.results.map(r=>r.id));
  for(const row of rows)if(row&&!seen.has(row.id)){seen.add(row.id);g.results.push(row);}
  g.results.sort((a,b)=>(b.score||0)-(a.score||0));
 }
 const keyOf=entry=>entry?entry.kind+'\n'+entry.row.id:null;
 // A group's shown rows: its best SHOWN, with the highlighted one kept among them when better rows came after it.
 function visible(kind,g){
  const rows=g.results.slice(0,SHOWN),mine=row=>kind+'\n'+row.id===held;
  if(held&&!rows.some(mine)){const kept=g.results.find(mine);if(kept)rows[rows.length-1]=kept;}
  return rows;
 }
 // The shown rows in order, each with its group: what Up and Down move through.
 function flat(){
  const rows=[];
  for(const [kind,g] of ordered())for(const row of visible(kind,g))rows.push({kind,row});
  return rows;
 }
 // The highlighted row as the list shows it now.
 const chosen=()=>held?flat().find(entry=>keyOf(entry)===held)||null:null;
 function ordered(){return [...groups.entries()].sort(([a],[b])=>(KINDS.indexOf(a)+1||99)-(KINDS.indexOf(b)+1||99));}

 async function searchAgents(){
  if(agents&&Date.now()-agents.at<AGENTS_TTL_MS)return agents.rows;
  try{const value=await request('/api/search/agents');agents={at:Date.now(),rows:Array.isArray(value?.agents)?value.agents:[],note:value?.note?text(value.note):''};}
  catch{agents={at:Date.now(),rows:[],note:text('Agents could not be searched now.')};}
  return agents.rows;
 }
 async function loadRecents(){
  if(recents)return recents;
  try{const value=await request('/api/search/recent');recents=Array.isArray(value?.results)?value.results:[];}catch{recents=[];}
  return recents;
 }

 function local(q){
  const shown=(rows,kind)=>rows.map(row=>({...row,kind:row.kind||kind,score:row.score??score(q,row.title,{keywords:row.keywords||[]})}))
   .filter(row=>row.score>0);
  add('workspace',shown(workspaces().map(w=>({kind:'workspace',id:'workspace:'+w.id,title:w.name,subtitle:w.current?text('Current workspace'):text('Saved workspace'),
   open:{workspace:w.id},preview:[{label:text('Windows'),value:String(w.windows??'')}].filter(p=>p.value)})),'workspace'));
  add('action',q?shown(actions().map(a=>({kind:'action',id:'action:'+a.id,title:text(a.title),keywords:a.keywords||[],open:{action:a.id}})),'action'):[]);
  const recent=(recents||[]).map(row=>({...row,score:score(q,row.title,{codes:row.codes||[],keywords:[row.subtitle||'']})})).filter(row=>row.score>0);
  add('recent',q?recent:recent.slice(0,RECENT_SHOWN));
 }

 async function run(q){
  const id=++serial;reset();query=q;listing=false;await loadRecents();if(id!==serial)return;local(q);
  // The fixed order stays: pages, instruments and agents hold their headings, each with its seconds, until the owners
  // have been listed and asked, so a group that answers late doesn't land above rows already shown.
  if(q){listing=true;listingSince=Date.now();for(const kind of HELD.filter(kind=>kind!=='agent'||q.length>=2))group(kind).pending.set(OWNERS,listingSince);}
  draw();
  if(!q)return;
  const rows=await searchAgents();if(id!==serial)return;
  listing=false;
  if(agents?.note)status=agents.note;
  for(const agent of rows)ask(agent,q,id);
  if(q.length>=2)askDirectory(q,id);
  // A held group that no owner answers gives its room, as an empty group does.
  settle(id,OWNERS,HELD);
 }
 // An answer that came, or didn't, for search `id`; an older search's answer changes nothing in this one.
 function settle(id,place,kinds){if(id!==serial)return;for(const kind of kinds)group(kind).pending.delete(place);draw();}
 function failed(id,place,kinds,name,reason){if(id===serial)for(const kind of kinds)group(kind).failed.set(place,{name,reason:reason||text('no answer')});}
 // One owner asked for the text of search `id`, for each kind it answers.
 function ask(agent,q,id){
  const kinds=agent.kinds||[],started=Date.now();
  for(const kind of kinds){group(kind).pending.set(agent.agentId,started);group(kind).failed.delete(agent.agentId);}
  request('/api/search',{method:'POST',body:{agent:agent.agentId,query:q,language:language(),limit:SHOWN}}).then(value=>{
   if(id!==serial)return;
   const byKind=new Map();for(const row of value?.results||[])byKind.set(row.kind,[...(byKind.get(row.kind)||[]),row]);
   for(const [kind,list] of byKind)add(kind,list.map(row=>({...row,from:agent.agentId})));  // `from`: whose terms an AI app's search follows
   if(value?.note)for(const kind of kinds)if(!group(kind).results.length)group(kind).note=value.note;
  }).catch(error=>failed(id,agent.agentId,kinds,agent.name,error?.message))
  .finally(()=>settle(id,agent.agentId,kinds));
 }
 // Plaza's directory asked for agents by name; its note ("Plaza is not answering.") is a failure too.
 function askDirectory(q,id){
  const g=group('agent'),name=text('the agent directory');g.pending.set(DIRECTORY,Date.now());g.failed.delete(DIRECTORY);
  request('/api/search/directory?q='+encodeURIComponent(q)).then(value=>{
   if(id!==serial)return;
   add('agent',value?.results||[]);
   if(value?.note)failed(id,DIRECTORY,['agent'],name,text(value.note));
  }).catch(error=>failed(id,DIRECTORY,['agent'],name,error?.message))
  .finally(()=>settle(id,DIRECTORY,['agent']));
 }
 // Retry: ask that one place again for the same text; the list of owners itself searches again from the start.
 function retry(place){
  if(place===OWNERS){agents=null;run(query);}
  else if(place===DIRECTORY){if(query.length>=2)askDirectory(query,serial);draw(false);}
  else{const agent=(agents?.rows||[]).find(row=>row.agentId===place);if(agent)ask(agent,query,serial);draw(false);}
  field()?.focus();
 }

 // The pages that open on a kind of item (gap 3), asked of the agents that answer pages, kept a minute.
 async function pagesFor(kind){
  const kept=openIn.get(kind);if(kept&&Date.now()-kept.at<OPEN_IN_TTL_MS)return kept.pages;
  const owners=(await searchAgents()).filter(a=>(a.kinds||[]).includes('page'));
  const answers=await Promise.all(owners.map(a=>request('/api/search',{method:'POST',body:{agent:a.agentId,query:'',takes:kind,kinds:['page'],language:language(),limit:SHOWN}})
   .then(v=>(v?.results||[]).map(row=>({...row,from:a.agentId}))).catch(()=>[])));
  const pages=answers.flat().filter(r=>r.kind==='page'&&r.open?.key&&(r.takes||[]).some(t=>t.type===kind));
  openIn.set(kind,{at:Date.now(),pages});return pages;
 }

 function ensure(){
  if(panel?.isConnected)return panel;
  stylesheet();
  panel=document.createElement('div');panel.className='universal-search';panel.dataset.universalSearch='';
  panel.innerHTML='<div class="us-list" role="listbox" id="universal-search-list"></div><aside class="us-detail" aria-live="polite"></aside><p class="us-keys"></p>';
  panel.addEventListener('mousedown',event=>{if(!event.target.closest('button'))event.preventDefault();});
  panel.addEventListener('mousemove',event=>{const row=event.target.closest('[data-index]');if(row&&Number(row.dataset.index)!==highlight){highlight=Number(row.dataset.index);held=keyOf(flat()[highlight]);moved=true;draw(false);}});
  panel.addEventListener('click',event=>{
   // A Retry asks again and leaves the list open: the click stops here, so the Terminal doesn't take it as a click
   // outside its command menu.
   const again=event.target.closest('[data-retry]');if(again){event.stopPropagation();retry(again.dataset.retry);return;}
   const row=event.target.closest('[data-index]');if(row){choose(flat()[Number(row.dataset.index)]);return;}
   const page=event.target.closest('[data-open-in]');if(page){const chosen=flat()[highlight];const pages=openIn.get(chosen?.row.kind)?.pages||[];choose(chosen,pages[Number(page.dataset.openIn)]);}
  });
  panel.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();cancelWaiting();field()?.focus();}});
  // Leaving the list lets it take its own height again, and its rows their places (#716).
  panel.querySelector('.us-list').addEventListener('mouseleave',event=>{
   const list=event.currentTarget;if(!list.style.height)return;
   list.style.height=list.style.paddingTop=list.style.paddingBottom='';if(panel?.contains(list))draw(false);
  });
  document.body.append(panel);
  tick=setInterval(()=>{if(!field()){close();return;}if(listing||[...groups.values()].some(g=>g.pending.size))draw(false);},1000);
  addEventListener('resize',place);
  return panel;
 }
 function place(){
  const f=field(),p=panel;if(!f||!p)return;
  // Under the box, from its left edge. Where the room right of that edge is too narrow for the results beside their
  // preview, the preview goes under the results; only a window narrower still moves the list left to fit.
  const box=(f.closest('form')||f).getBoundingClientRect(),room=Math.floor(innerWidth-Math.max(8,box.left)-8);
  const width=room>=STACK_BELOW?Math.min(760,room):Math.min(760,innerWidth-16);
  p.classList.toggle('stacked',room<SIDE_BY_SIDE&&room>=STACK_BELOW);
  p.style.width=width+'px';p.style.top=Math.round(box.bottom+6)+'px';
  p.style.left=Math.round(Math.max(8,Math.min(box.left,innerWidth-width-8)))+'px';
  // Under the Retis Terminal toolbar strip (a window about one row tall) the list takes the room the strip grows to.
  const strip=innerHeight<240&&!!document.querySelector('.retis-toolbar');
  p.style.maxHeight=Math.max(160,strip?Math.min(560,(screen.availHeight||800)-box.bottom-60):innerHeight-box.bottom-18)+'px';
 }

 function rowHTML(entry,index){
  const {row}=entry,code=(row.codes||[])[0];
  return `<div class="us-row${index===highlight?' is-highlighted':''}" role="option" id="us-option-${index}" data-index="${index}" aria-selected="${index===highlight}">`+
   `${row.badge?`<span class="us-badge">${esc(row.badge)}</span>`:''}<span class="us-title">${esc(row.title)}</span>`+
   `${row.subtitle?`<span class="us-sub">${esc(subtitle(row))}</span>`:''}${code?`<kbd class="us-code">${esc(code)}</kbd>`:''}</div>`;
 }
 // An agent's subtitle is its kind, in the viewer's words; other rows' subtitles are their owners' own.
 const subtitle=row=>row.kind==='agent'&&AGENT_WORDS[row.subtitle]?text(AGENT_WORDS[row.subtitle]):row.subtitle;
 function waiting(g){
  if(!g.pending.size)return '';
  const seconds=Math.max(0,Math.floor((Date.now()-Math.min(...g.pending.values()))/1000));
  return `<small class="us-waiting" role="status"><span class="us-spinner" aria-hidden="true"></span>${esc(text('Searching… {0} s',String(seconds)))}</small>`;
 }
 // Each place that didn't answer for a group, by its name and why, with its own Retry.
 function failedHTML(g){
  return [...g.failed].map(([place,{name,reason}])=>`<p class="us-note us-failed">${esc(text('Could not ask {0}: {1}',name,reason))}`+
   ` <button type="button" class="us-retry" data-retry="${esc(place)}">${esc(text('Retry'))}</button></p>`).join('');
 }
 function detailHTML(entry){
  if(!entry)return '';
  // "Opens on" names kinds of item (instrument), shown in the viewer's language.
  const shown=p=>p.label==='Opens on'?String(p.value).split(', ').map(kind=>text(KIND_WORDS[kind]||kind)).join(text(', ')):
   entry.row.kind==='agent'&&['Type','Status'].includes(p.label)&&AGENT_WORDS[p.value]?text(AGENT_WORDS[p.value]):
   entry.row.kind==='agent'&&p.label==='Where'&&p.value==='This computer'?text('This computer'):p.value;
  const {row}=entry,fields=(row.preview||[]).map(p=>`<div><dt>${esc(text(p.label))}</dt><dd>${esc(shown(p))}</dd></div>`).join('');
  let more='';
  if(!SELF.has(row.kind)){
   const kept=openIn.get(row.kind);
   more=`<h4>${esc(text('Open in'))}</h4>`+(!kept?`<p class="us-waiting">${esc(text('Finding pages…'))}</p>`:kept.pages.length?
    `<div class="us-open-in">${kept.pages.map((p,i)=>`<button type="button" data-open-in="${i}">${esc(p.title)}${(p.codes||[])[0]?` <kbd>${esc(p.codes[0])}</kbd>`:''}</button>`).join('')}</div>`:
    `<p class="us-note">${esc(text('No page opens on this yet.'))}</p>`);
  }
  return `<h3>${esc(row.title)}</h3>${row.subtitle?`<p class="us-sub">${esc(subtitle(row))}</p>`:''}${fields?`<dl>${fields}</dl>`:''}${more}`;
 }
 function draw(fetchDetail=true,follow=false){
  if(quiet)return;  // an AI app's search (find) draws nothing under the person's command bar
  const p=ensure(),list=p.querySelector('.us-list'),rows=flat();
  // While the pointer is on the list, rows that answer later never move the row under it (#716: a held group above
  // filled in, and the click landed on another row). The list keeps its height, and the row under the pointer (else the
  // highlighted one) stays at its place, the list scrolled by as much as the rows above it grew. Up and Down (`follow`)
  // still bring the highlighted row into view.
  const hover=list.matches(':hover'),anchor=hover&&!follow?list.querySelector('.us-row:hover')||list.querySelector('.is-highlighted'):null;
  const anchorKey=anchor?keyOf(drawn[Number(anchor.dataset.index)]):null,anchorTop=anchor?.getBoundingClientRect().top;
  if(hover&&!list.style.height)list.style.height=list.offsetHeight+'px';
  // The highlighted item stays highlighted wherever later rows put it. The best match is highlighted only when nothing
  // is yet, and while Enter waits for owners that hadn't answered when it was pressed (what Enter then opens), unless
  // the person moved it meanwhile.
  let at=deciding&&!moved?-1:rows.findIndex(entry=>keyOf(entry)===held);
  if(at<0){let top=0;rows.forEach((e,i)=>{if((e.row.score||0)>top){top=e.row.score||0;at=i;}});if(at<0&&rows.length)at=0;}
  highlight=at;held=keyOf(rows[at]);
  let index=0,html='';
  for(const [kind,g] of ordered()){
   const shown=visible(kind,g);
   if(!shown.length&&!g.pending.size&&!g.note&&!g.failed.size)continue;  // an empty group gives its room to the others
   html+=`<section class="us-group" data-kind="${esc(kind)}"><h3>${esc(text(TITLES[kind]||kind))}${waiting(g)}</h3>`+
    shown.map(e=>rowHTML({kind,row:e},index++)).join('')+(g.note&&!shown.length?`<p class="us-note">${esc(g.note)}</p>`:'')+failedHTML(g)+'</section>';
  }
  // Nothing to show says so, unless the owners couldn't be listed: the line over the list says that, and they may have some.
  // While the owners are still being listed nothing has been asked: the line says it is searching, with its seconds.
  if(!html&&!status)html=`<p class="us-empty">${esc(listing?text('Searching… {0} s',String(Math.max(0,Math.floor((Date.now()-listingSince)/1000)))):
   query?text('No matches. Enter searches agent workspaces.'):text('Type to search pages, instruments, agents and workspaces.'))}</p>`;
  // A Retry the person moved to stays focused through the redraw.
  const again=list.contains(document.activeElement)?document.activeElement.dataset?.retry:null;
  list.innerHTML=(status?`<p class="us-note us-failed">${esc(status)} <button type="button" class="us-retry" data-retry="${OWNERS}">${esc(text('Retry'))}</button></p>`:'')+html;
  drawn=rows;
  if(again)list.querySelector(`[data-retry="${CSS.escape(again)}"]`)?.focus();
  const chosen=rows[highlight];
  p.querySelector('.us-detail').innerHTML=detailHTML(chosen);
  p.querySelector('.us-detail').hidden=!chosen;
  p.classList.toggle('no-detail',!chosen);
  p.querySelector('.us-keys').textContent=text(chosen&&!SELF.has(chosen.row.kind)?'↑↓ choose · Enter open · Tab pages for it · Esc close':'↑↓ choose · Enter open · Esc close');
  const f=field();if(f){f.setAttribute('aria-controls','universal-search-list');f.setAttribute('aria-expanded','true');
   if(chosen)f.setAttribute('aria-activedescendant','us-option-'+highlight);else f.removeAttribute('aria-activedescendant');}
  const anchorAt=anchorKey?rows.findIndex(entry=>keyOf(entry)===anchorKey):-1,kept=anchorAt>=0?list.querySelector(`[data-index="${anchorAt}"]`):null;
  if(kept)hold(list,kept,anchorTop);else list.querySelector('.is-highlighted')?.scrollIntoView({block:'nearest'});
  place();
  if(fetchDetail&&chosen&&!SELF.has(chosen.row.kind)&&!openIn.has(chosen.row.kind))pagesFor(chosen.row.kind).then(()=>draw(false)).catch(()=>{});
 }

 // The row back at `top`: the list scrolls by as far as it moved, given room above or below it while the pointer is on
 // the list (the frozen list may hold fewer rows than its height).
 function hold(list,row,top){
  let shift=row.getBoundingClientRect().top-top;
  if(-shift>list.scrollTop){list.style.paddingTop=parseFloat(getComputedStyle(list).paddingTop)-shift-list.scrollTop+'px';shift=row.getBoundingClientRect().top-top;}
  const room=list.scrollHeight-list.clientHeight-list.scrollTop;
  if(shift>room)list.style.paddingBottom=parseFloat(getComputedStyle(list).paddingBottom)+shift-room+'px';
  list.scrollTop+=shift;
 }

 async function keep(row){
  const {score:_s,from:_f,...kept}=row;
  try{await request('/api/search/recent',{method:'POST',body:{result:kept}});recents=null;}catch{}
 }
 function clickAction(action,data={}){
  const button=document.createElement('button');button.type='button';button.hidden=true;button.dataset.action=action;
  for(const [key,value] of Object.entries(data))button.dataset[key]=value;
  document.body.append(button);button.click();button.remove();
 }
 async function choose(entry,page=null,mine=begin()){
  if(!entry){done(mine);return false;}
  const row=entry.row;
  try{
   // `from`: the owner that answered the row, so only its library is asked (#331); a Recent row has none.
   if(row.kind==='page'){close(true);await openPage({key:row.open?.key,from:row.from,name:row.title});keep(row);}
   else if(row.kind==='agent'){close(true);await openAgent({id:row.open?.agent,name:row.title});keep(row);}
   else if(row.kind==='workspace'){close(true);clickAction('load-workspace',{workspaceId:row.open?.workspace});}
   else if(row.kind==='action'){close(true);clickAction(row.open?.action);}
   else{
    const pages=page?[page]:await pagesFor(row.kind),target=pages[0],take=(target?.takes||[]).find(t=>t.type===row.kind);
    if(mine.cancelled)return false;
    if(!target||!take){notice(text('No page opens on this yet.'));return false;}
    close(true);
    await openPage({key:target.open.key,from:target.from,name:target.title,parameters:{[take.parameter]:itemValue(row.open?.item,take)}});keep(row);
   }
   after(row);return true;
  }catch(error){notice(error?.message||String(error));return false;}
  finally{done(mine);}
 }

 function open(){const f=field();if(!f)return;query=f.value.trim();run(query);}
 function close(done=false){
  cancelWaiting();clearTimeout(timer);serial++;listing=false;clearInterval(tick);tick=null;removeEventListener('resize',place);
  panel?.remove();panel=null;const f=field();if(f){f.setAttribute('aria-expanded','false');f.removeAttribute('aria-activedescendant');}
  if(done)recents=null;
 }

 // The list opens when the person types, or presses Down in the box, never on focus alone: the command bar's own
 // panel keeps its buttons under the box.
 document.addEventListener('input',event=>{
  if(!event.target.matches?.(input))return;
  cancelWaiting();
  clearTimeout(timer);const value=event.target.value.trim();timer=setTimeout(()=>run(value),DEBOUNCE_MS);
 });
 document.addEventListener('focusout',event=>{if(event.target.matches?.(input))setTimeout(()=>{if(panel&&!panel.contains(document.activeElement)&&document.activeElement!==field())close();},150);});
 document.addEventListener('keydown',event=>{
  if(!event.target.matches?.(input))return;
  if(event.key==='Escape')cancelWaiting();
  if(!panel){if(event.key==='ArrowDown'){event.preventDefault();open();}return;}
  const rows=flat();
  if(event.key==='ArrowDown'||event.key==='ArrowUp'){
   event.preventDefault();if(!rows.length)return;moved=true;
   highlight=(highlight+(event.key==='ArrowDown'?1:-1)+rows.length)%rows.length;held=keyOf(rows[highlight]);draw(true,true);return;
  }
  if(event.key==='Tab'&&!event.shiftKey&&rows[highlight]&&!SELF.has(rows[highlight].row.kind)){
   const first=panel.querySelector('[data-open-in]');if(first){event.preventDefault();first.focus();return;}
  }
  // Tab reaches a Retry when nothing else in the list takes it.
  if(event.key==='Tab'&&!event.shiftKey){const again=panel.querySelector('[data-retry]');if(again){event.preventDefault();again.focus();}}
 },true);
 return {
  /** Enter in the command bar: open the highlighted result; with none, the fallback. True when it opened one. */
  async submit(value){
   // This Enter is the last one: an earlier Enter or choice still waiting opens nothing.
   const mine=begin();
   const typed=!panel||fold(value)!==fold(query);
   // The row highlighted for this text as Enter is pressed opens at once, whatever is still on its way (#329).
   const now=typed?null:chosen();
   if(now)return choose(now,null,mine);
   // Enter before the answers came (a code typed quickly), or with nothing highlighted yet: ask now if the text is
   // newer, and wait a little for the owners that answer, the best match highlighted meanwhile. `run` returns once
   // every owner has been asked, before their answers.
   try{
    if(typed){clearTimeout(timer);await run(String(value||'').trim());}
    deciding=true;
    try{
     for(const until=Date.now()+SUBMIT_WAIT_MS;!mine.cancelled&&Date.now()<until&&[...groups.values()].some(g=>g.pending.size)&&!flat().some(e=>(e.row.score||0)>=90);)
      await new Promise(resolve=>setTimeout(resolve,100));
     if(panel&&!mine.cancelled)draw(false);
    }finally{deciding=false;}
    // Esc, new text, the list closing, another Enter or a choice meanwhile: this Enter opens nothing.
    if(mine.cancelled)return false;
    const entry=panel?chosen():null;
    if(entry)return choose(entry,null,mine);
    close();fallback(value);return false;
   }finally{done(mine);}
  },
  open,close,
  /** An AI app's search (mcp_access.py search): the same owners asked the same way as the box asks them, drawing
   * nothing, with every group's results once its owners answered or `seconds` passed. */
  async find(value,{seconds=8}={}){
   if(panel)close();
   quiet=true;
   try{
    await run(String(value||'').trim());const id=serial;
    for(const until=Date.now()+Math.min(20,Math.max(1,seconds))*1000;id===serial&&Date.now()<until&&[...groups.values()].some(g=>g.pending.size);)
     await new Promise(resolve=>setTimeout(resolve,100));
    const row=r=>({id:r.id,kind:r.kind,title:r.title,...(r.subtitle?{subtitle:r.subtitle}:{}),...(r.codes?{codes:r.codes}:{}),
     ...(r.preview?{preview:r.preview}:{}),...(r.from?{from:r.from}:{}),opensItself:SELF.has(r.kind)});
    // A group's note also names each place that didn't answer for it, and why.
    const note=g=>[g.note,...[...g.failed.values()].map(f=>text('Could not ask {0}: {1}',f.name,f.reason))].filter(Boolean).join(' ');
    return {query,groups:ordered().map(([kind,g])=>({kind,results:g.results.slice(0,SHOWN).map(r=>row({...r,kind:r.kind||kind})),
     ...(g.pending.size?{pending:g.pending.size}:{}),...(note(g)?{note:note(g)}:{})})).filter(g=>g.results.length||g.note||g.pending)};
   }finally{quiet=false;}
  },
  /** The pages that open on a kind of item (Open in), as the detail pane lists them. */
  async openIn(kind){return (await pagesFor(String(kind||''))).map(p=>({key:p.open.key,title:p.title,takes:(p.takes||[]).map(t=>t.type)}));},
  /** Open a result of the last search by its id, as choosing it does; `page` (a key from openIn) opens an item there.
   * `refuse(row)` names a result an AI app may not open. */
  async openResult(id,page=null,refuse=()=>''){
   const entry=ordered().flatMap(([kind,g])=>g.results.map(row=>({kind,row}))).find(e=>e.row.id===id);
   if(!entry)throw new Error('That result is not in the last search; search again.');
   const refused=refuse(entry.row);if(refused)throw new Error(refused);
   let target=null;
   if(page){target=(await pagesFor(entry.row.kind)).find(p=>p.open?.key===page);if(!target)throw new Error('That page does not open on this item; list its pages first.');}
   if(!await choose(entry,target))throw new Error('No page opens on this yet.');
   return {opened:entry.row.title||id,kind:entry.row.kind};
  },
  /** For tests and an AI app's view of the box: the groups as they are now. */
  state:()=>({query,groups:ordered().map(([kind,g])=>({kind,results:g.results.map(r=>r.id),pending:g.pending.size,note:g.note,failed:[...g.failed.keys()]})),highlight}),
 };
}
