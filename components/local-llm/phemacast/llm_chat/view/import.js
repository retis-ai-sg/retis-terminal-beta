/* Local Chat's import page (從其他應用程式匯入; release 0.3 #10, Alvin, 2026-12-22, "Approve the note",
   docs/plans/release-0.3-10-import.md): what Hermes, OpenClaw, Claude Code and Codex keep about the person on this
   computer, opened from the Memory tab. A list of the files found beside the chosen one (phemacast's list-detail kit).
   A file's name, place, size and date show first; its text is read only when the person presses Open, and shows in
   parts. Nothing is ticked beforehand: the person keeps each part, as a memory, a long note or in My instructions.
   Everything here is a button, and no AI action is declared: an AI app never lists, opens or keeps these files. */
(()=>{
'use strict';
const PLACES=['memory','note','instructions'];

function mount(box,ctx){
 const {kit,t,el,btn,call,run,note,when,bridge,kindName,kinds}=ctx;
 const f=(s,...a)=>kit.format(t(s),...a);
 let files=[],projects=[],project=null,open=null,busy=false,disposed=false;
 const bar=el('div','lc-admin-bar'),hint=el('p','lc-status'),body=el('div','lc-fill');
 box.classList.add('lc-page');box.replaceChildren(bar,hint,body);
 const size=n=>n>=1024?f('{0} KB',Math.max(1,Math.round(n/1024))):f('{0} bytes',n);
 const holds={memory:'Memory',instructions:'Instructions',skill:'Skill',project:'Project memories'};
 const placeName=to=>t(to==='memory'?'Memory':to==='note'?'Long note':'My instructions');
 const app=row=>row.app==='Shared skills'?t(row.app):row.app;
 const iso=at=>at?new Date(at*1000).toISOString():'';
 const list=kit.mountListDetail(body,{locale:ctx.locale(),kept:bridge.kept,name:'import',label:t('Files found'),filter:t('Search files'),
  columns:[{key:'name',label:t('File'),value:r=>r.name},
   {key:'app',label:t('App'),below:true,value:r=>app(r),text:r=>app(r)+' · '+t(holds[r.holds]||'Memory')},
   {key:'modified',label:t('Changed'),sort:'time',hidden:true,value:r=>iso(r.modified)}],
  key:r=>r.id,itemName:r=>r.name,search:r=>[r.name,app(r),r.path||'',t(holds[r.holds]||'')].join(' '),
  sort:{key:'app',descending:false},redraw:'choice',empty:t('Nothing was found from Hermes, OpenClaw, Claude Code or Codex.'),
  detail:(r,pane)=>drawFile(r,pane)});
 // One call at a time here: the buttons beside it wait, with its seconds, until Local LLM has answered.
 async function waiting(place,buttons,fn){
  if(busy)return;
  busy=true;for(const b of buttons)b.disabled=true;
  const line=kit.waitingLine(place,t('Waiting for Local LLM… {0} s'),ctx.locale());
  try{return await fn();}finally{busy=false;line.stop();for(const b of buttons)b.disabled=false;}
 }
 const field=(label,value)=>{const g=el('div','lc-field-group');g.append(el('span','lc-label',t(label)),el('span',null,value));return g;};

 function drawBar(){
  if(disposed)return;
  const parts=[btn('Back to memory','',()=>ctx.close())];
  if(project)parts.push(btn('All files','',()=>run(()=>load(null))));
  bar.replaceChildren(...parts);
  hint.textContent=project?f('Memories Claude Code keeps for {0}. Open a file to read it.',project.name)
   :t('Only names are listed so far. Open a file to read it, then keep the parts you want. The other apps’ files are never changed.');
 }
 function drawFile(r,pane){
  const detail=el('div','lc-detail');
  pane.replaceChildren(detail);
  const about=el('div','lc-about');
  about.append(field('App',app(r)+' · '+t(holds[r.holds]||'Memory')));
  detail.append(el('h3',null,r.name),about);
  if(r.holds==='project'){
   about.append(field('Files',String(r.files)));
   detail.append(el('p','lc-status',t('Mostly notes about work on that project. Its files are listed when you open it.')));
   const steps=el('div','lc-steps'),go=btn('Open project','lc-primary',()=>run(()=>waiting(detail,[go],()=>load(r))));
   steps.append(go);detail.append(steps);return;
  }
  about.append(field('Where it is',r.path),field('Size',size(r.size)),field('Changed',when(r.modified)));
  if(r.large){detail.append(el('p','lc-status',t('This file is too large to bring in.')));return;}
  if(open?.id===r.id){drawParts(detail);return;}
  const steps=el('div','lc-steps'),read=btn('Open','lc-primary',()=>run(()=>waiting(detail,[read],()=>openFile(r))));
  steps.append(read);detail.append(steps);
 }
 const where=r=>({file:r.id,...(project?{project:project.id}:{})});
 async function openFile(r){
  const got=await call('llm_chat_import',{action:'open',...where(r)});
  open={id:r.id,row:r,...got,ticked:new Map()};
  if(!disposed)list.redraw();
 }

 // ---- a file's parts, each with its own Keep and where it goes ---------------------------------------------------------
 const taken=to=>[...open.ticked].filter(([,c])=>c.to===to);
 const partOf=number=>open.parts.find(p=>p.part===number);
 const instructionsLeft=()=>open.room.instructions-taken('instructions').reduce((n,[number])=>n+partOf(number).text.length+2,0);
 // Whether a part may go somewhere, its own choice now left out of the count.
 function fits(part,to){
  if(to==='memory'&&!part.short)return false;
  if(to!=='instructions'&&!open.memory)return false;
  const now=open.ticked.get(part.part)?.to;
  if(to==='instructions')return instructionsLeft()+(now==='instructions'?part.text.length+2:0)>=part.text.length;
  return open.room[to]-taken(to).length+(now===to?1:0)>=1;
 }
 function drawParts(detail){
  const intro=el('p','lc-status'),holder=el('div','lc-parts'),foot=el('div','lc-parts-foot');
  detail.append(intro,holder,foot);
  const nodes=new Map();
  const redraw=()=>{for(const [part,node] of nodes)drawPart(part,node);drawFoot();};
  function drawPart(part,node){
   const choice=open.ticked.get(part.part),head=el('div','lc-part-head');
   // A short part is its own title.
   const alone=part.text.replace(/\s+/g,' ').trim()===part.title;
   head.append(el('strong',null,part.title));
   if(part.unsafe)head.append(el('span','lc-tag',t('Looks like it holds a key or number: not kept')));
   else if(part.kept)head.append(el('span','lc-tag',t('Kept already')));
   else{
    const first=[part.to,...PLACES].find(to=>fits(part,to));
    const keep=btn(choice?'Chosen':'Keep this',choice?'lc-on':'',()=>{
     if(choice)open.ticked.delete(part.part);else open.ticked.set(part.part,{to:first,kind:'note'});redraw();});
    keep.setAttribute('aria-pressed',String(!!choice));keep.disabled=!choice&&!first;
    head.append(el('span','lc-spacer'),keep);
   }
   node.className='lc-part'+(choice?' lc-part-on':'');
   node.replaceChildren(head,...(alone?[]:[el('p','lc-text',part.text)]));
   if(!choice)return;
   const to=el('div','lc-steps');
   to.append(el('span','lc-label',t('Goes to')),...PLACES.map(place=>{
    const b=btn('',choice.to===place?'lc-on':'',()=>{open.ticked.set(part.part,{...choice,to:place});redraw();});
    b.textContent=placeName(place);b.disabled=choice.to!==place&&!fits(part,place);return b;}));
   node.append(to);
   if(choice.to==='instructions'){node.append(el('p','lc-status',t('My instructions tell every model how to answer you. Read this part before you keep it.')));return;}
   const kind=el('div','lc-steps');
   kind.append(el('span','lc-label',t('Kind')),...kinds().map(k=>{
    const b=btn('',choice.kind===k.id?'lc-on':'',()=>{open.ticked.set(part.part,{...choice,kind:k.id});redraw();});
    b.textContent=kindName(k.id);return b;}));
   node.append(kind);
  }
  function drawFoot(){
   const count=open.ticked.size,steps=el('div','lc-steps');
   const keep=btn('',count?'lc-primary':'',()=>run(()=>waiting(foot,[...foot.querySelectorAll('button')],keepChosen)));
   keep.textContent=f(count===1?'Keep {0} part':'Keep {0} parts',count);keep.disabled=!count;
   steps.append(keep);
   if(open.next!==null){const more=btn('','',()=>run(()=>waiting(foot,[...foot.querySelectorAll('button')],async()=>{
     const at=open,got=await call('llm_chat_import',{action:'open',...where(at.row),from:at.next});
     if(disposed||open!==at)return;
     if(got.seen!==at.seen){open=null;list.redraw();throw Error(t('This file changed since you opened it. Open it again.'));}
     at.parts.push(...got.parts);at.next=got.next;addNodes(got.parts);redraw();})));
    more.textContent=f('Show more ({0} of {1})',open.parts.length,open.count);steps.append(more);}
   steps.append(el('span','lc-status',f('Room left: {0} memories, {1} long notes, {2} characters of My instructions.',
    Math.max(0,open.room.memory-taken('memory').length),Math.max(0,open.room.note-taken('note').length),Math.max(0,instructionsLeft()))));
   foot.replaceChildren(steps);
  }
  function addNodes(parts){for(const part of parts){const node=el('div','lc-part');nodes.set(part,node);holder.append(node);}}
  intro.textContent=!open.count?t('This file has no text to keep.'):[
   open.memory?'':t('Memory is off, so parts can go only to My instructions. Turn memory on to keep the others.'),
   t('A long note is told to the model by its title; a model that can use tools reads its text when it needs it.')].filter(Boolean).join(' ');
  addNodes(open.parts);
  if(open.count)redraw();
 }
 async function keepChosen(){
  const at=open,parts=[...at.ticked].sort((a,b)=>a[0]-b[0]).map(([part,choice])=>({part,to:choice.to,...(choice.to==='instructions'?{}:{kind:choice.kind})}));
  const got=await call('llm_chat_import',{action:'keep',...where(at.row),seen:at.seen,parts});
  ctx.took(got.memory);
  if(parts.some(p=>p.to==='instructions'))ctx.instructions?.(got.instructions);
  if(disposed)return;
  open=null;
  // Read again, so what was just kept says so and the room left is right.
  await openFile(at.row);
  note(f(got.kept===1?'Kept {0} part.':'Kept {0} parts.',got.kept));
 }

 async function load(into){
  const stop=list.wait(t('Looking for files… {0} s'));
  try{
   const got=await call('llm_chat_import',into?{project:into.id}:{});
   if(disposed)return;
   project=into;files=got.files;projects=got.projects;open=null;
   list.update([...files,...projects]);drawBar();
  }finally{stop();}
 }
 drawBar();run(()=>load(null));
 return {relabel(){drawBar();list.redraw();},dispose(){disposed=true;list.dispose();}};
}
globalThis.phemacastLocalChatImport=Object.freeze({mount});
})();
