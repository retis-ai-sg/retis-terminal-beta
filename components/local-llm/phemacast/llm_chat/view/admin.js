/* Local Chat's admin page (Alvin, 2026-12-05, Office LLM plan): the models people may use and the default, what is
   running and waiting (stop any), who has used it (delete a person's history), the log of questions and answers (on or
   off, how long it is kept, its entries and an export), and the settings. Each is a list beside its detail, drawn by
   phemacast's list-detail kit. Only this computer, Admin devices and the computer owner's own account reach its
   operations (Retis MAS Manager decides); the chat page shows its tab only when they answer. Its one set of input fields
   is a preset's name, prompt, temperature and answer length (Alvin, 2026-12-09, "Allow them"); every other choice is a
   button. It declares no AI actions (presets, deletes, the log, exports and settings are the owner's own).
   Phases 2 and 3 (Alvin, 2026-12-09): Presets, the prompts people choose for a conversation (翻譯, 會議紀錄, 公文 to
   start), each with its own temperature and answer length; Library, the office library's collections read from the
   folder set in Retis MAS Manager, their files and how each was read, and Read again.
   A choice's buttons wait while Local LLM takes it, with the seconds beside them (F11: a call through the Terminal takes
   a few seconds). This computer's own questions are named in the page's language (F4).
   F19 (walk round 5, 2026-12-09): showing a section (or the admin tab) reads its state again, with the waiting line and
   its seconds, and a switch first reads what Local LLM holds now, then acts on that: pressing "Turn the log on" while
   another page has already turned it on changes nothing and says so. */
(()=>{
'use strict';
const SECTIONS=['models','now','people','presets','library','log','settings'];
const NAMES={models:'Models',now:'Now',people:'People',presets:'Presets',library:'Library',log:'Log',settings:'Settings'};
const NEW_PRESET='new';
// The choices each setting offers, as buttons.
const STEPS={history_days:[7,30,90,180,365,730],answers_per_server:[1,2,3,4],longest_answer:[60,120,300,600,1200],
 longest_wait:[60,300,600,1200,1800],context_chars:[8000,16000,24000,48000,96000],log_days:[30,90,180,365,730,1825]};

function mount(box,ctx){
 const {kit,t,say,el,btn,call,run,note,when,bridge}=ctx;
 const f=(s,...a)=>kit.format(t(s),...a);
 let section='models',overview=null,people=[],entries=[],more=false,confirm=null,exported=null,timer=null,disposed=false,
  presets=[],drafting=false,library=null,libraryTimer=null;
 const bar=el('div','lc-admin-bar'),hint=el('p','lc-status'),body=el('div','lc-fill');
 const tabs=Object.fromEntries(SECTIONS.map(id=>[id,btn(NAMES[id],'',()=>show(id))]));
 const refresh=btn('Refresh','lc-ghost',()=>run(()=>load(true)));
 box.replaceChildren(bar,hint,body);
 const holders=Object.fromEntries(SECTIONS.map(id=>[id,el('div','lc-fill')]));
 body.replaceChildren(...Object.values(holders));
 const option=list=>({locale:ctx.locale(),kept:bridge.kept,...list});
 // Who asked: this computer by the page's word for it, the others by their names, an account signed in to this
 // computer's Terminal too (it came from This computer, which Came says).
 const nameOf=r=>r.kind==='computer'||r.person==='this-computer'?t('This computer'):r.name;
 // A choice's call: its buttons wait, and its seconds show beside them until Local LLM has answered. Buttons a draw
 // took off the page meanwhile stay as they are: the surface forgets nodes off the page (surface.mjs sweep), and the new
 // draw's are enabled. A detail's buttons are marked gone by its cleanup (`drawn`), which the list calls before it
 // clears or redraws the pane; the log's day buttons when they are drawn again.
 const gone=new WeakSet();
 const drawn=buttons=>()=>{for(const b of buttons)gone.add(b);};
 async function pending(buttons,place,fn){
  const line=kit.waitingLine(place,t('Waiting for Local LLM… {0} s'),ctx.locale());
  for(const b of buttons)b.disabled=true;
  try{return await fn();}finally{line.stop();for(const b of buttons)if(!gone.has(b))b.disabled=false;}
 }
 const stepsOf=node=>[...node.querySelectorAll('button')];

 // ---- models: each model of each server here, under its server; allowed or not, and the default -------------------
 // Only what is on this computer (release 0.3.5): the servers found, each a heading over its models, and last the
 // models saved here that no server has now, under Not found on this computer, which change only when the owner says.
 const SAVED={default:'Default model',offered:'Offered in Local Chat',acts:'Acts in the Terminal'};
 const MISSING='~missing';
 const models=kit.mountListDetail(holders.models,option({name:'admin-models',label:t('Models'),filter:t('Search models'),
  columns:[{key:'model',label:t('Model'),text:m=>m.model+(m.isDefault?' · '+t('default'):'')},
   {key:'server',label:t('Server'),below:true,text:m=>m.missing?[t('not found'),...m.saved.map(kind=>t(SAVED[kind]))].join(' · ')
    :[m.server,m.allowed?t('offered'):t('not offered'),...(m.acts&&m.tools!==false?[t('may act')]:[])].join(' · ')}],
  key:m=>m.server_id+'/'+m.model,itemName:m=>m.model,state:m=>m.allowed&&!m.missing?'':'stopped',redraw:'always',
  group:m=>m.group,
  empty:t('No model server with models is running on this computer.'),detail:(m,pane)=>m.missing?drawMissing(m,pane):drawModel(m,pane)}));
 const everyModel=btn('Offer every model','',()=>run(()=>pending([everyModel],models.panes.extra,async()=>{
  await fresh();
  if(!overview.allowed.length)return note(t('Every model was already offered.'));
  overview=await call('llm_admin_set_models',{allowed:[],language:ctx.locale()});draw();told();note(t('Saved'));})));
 const offeredNote=el('p','lc-status'),foundNote=el('p','lc-status');
 models.panes.extra.append(foundNote,everyModel,offeredNote);
 // The servers found, as one short line over the list: each with its models, or why it has none; none, said so. A cloud
 // vendor on the owner's key (release 0.3.5) is marked so: whether it took the key, and how many models it lists.
 const serverName=s=>s.cloud?f('{0} · cloud',s.name):s.name;
 const serverText=s=>s.state==='ready'?f(s.count===1?'{0} · 1 model':'{0} · {1} models',serverName(s),s.count)
  :s.state==='refused'?f('{0} · key refused',serverName(s)):s.state==='unreached'?f('{0} · not reached',serverName(s))
  :s.cloud?f('{0} · no model listed',serverName(s))
  :s.state==='key'?f('{0} · asks for a key',s.name):s.state==='off'?f('{0} · not found now',s.name)
  :s.state==='error'?f('{0} · not a model server',s.name):f('{0} · no model ready',s.name);
 const foundText=()=>{const found=overview?.found||[];
  return found.length?f('Found: {0}.',found.map(serverText).join(ctx.locale().startsWith('zh')?'、':', ')):t('No model server found on this computer.');};
 function modelRows(){
  const o=overview||{servers:[]};
  return [...o.servers.flatMap((s,at)=>s.models.map(m=>({model:m.model,server:s.name,server_id:s.id,allowed:m.allowed,acts:!!m.acts,tools:m.tools,
   isDefault:o.default?.model===m.model&&o.default?.provider===s.id,group:{key:s.id,label:serverName(s),rank:at}}))),
   ...(o.missing||[]).map(m=>({model:m.model,server:'',server_id:MISSING,missing:true,saved:m.saved,allowed:false,
    group:{key:MISSING,label:t('Not found on this computer'),rank:o.servers.length}}))];
 }
 // A model saved here that no server has now: what it is saved as, and a button for each, pressed only by the owner.
 const plain=name=>String(name).replace(/:latest$/,'');
 function drawMissing(m,pane){
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(m.model)}</h3>${kit.fieldsMarkup([{label:t('About'),fields:[
   {label:t('State'),value:t('No model server on this computer has it now.')},
   {label:t('Saved as'),value:m.saved.map(kind=>t(SAVED[kind])).join(' · ')}]}],{locale:ctx.locale()})}</div>`;
  const steps=el('div','lc-steps'),detail=pane.querySelector('.lc-detail');
  // Each acts on what Local LLM holds when pressed (F19).
  const still=async kind=>{await fresh();const now=(overview.missing||[]).find(r=>r.model===m.model);return !!now&&now.saved.includes(kind);};
  if(m.saved.includes('default'))steps.append(btn('Stop using it as the default','',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   if(!await still('default'))return note(t('It was already not the default.'));
   overview=await call('llm_admin_set_models',{default:'',language:ctx.locale()});draw();told();note(t('Saved'));}))));
  if(m.saved.includes('offered'))steps.append(btn('Stop offering it','',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   if(!await still('offered'))return note(t('It was already not offered.'));
   // An empty list offers every model: one more model must stay offered first.
   const list=(overview.allowed||[]).filter(name=>plain(name)!==plain(m.model));
   if(!list.length)throw Error(t('Offer another model first.'));
   overview=await call('llm_admin_set_models',{allowed:list,language:ctx.locale()});draw();told();note(t('Saved'));}))));
  if(m.saved.includes('acts'))steps.append(btn('Stop letting it act','',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   if(!await still('acts'))return note(t('It was already not allowed to act.'));
   const list=(overview.acting||[]).filter(name=>plain(name)!==plain(m.model));
   overview=await call('llm_admin_set_models',{acting:list,language:ctx.locale()});draw();told();note(t('Saved'));}))));
  detail.append(steps,el('p','lc-status',t('Kept until you choose otherwise; it is offered again once a server here has it.')));
  return drawn(stepsOf(steps));
 }
 function drawModel(m,pane){
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(m.model)}</h3>${kit.fieldsMarkup([{label:t('About'),fields:[
   {label:t('Server'),value:m.server},{label:t('Offered in Local Chat'),value:m.allowed?t('Yes'):t('No')},
   {label:t('Default model'),value:m.isDefault?t('Yes'):t('No')},{label:t('Acts in the Terminal'),value:actsText(m)}]}],{locale:ctx.locale()})}</div>`;
  const steps=el('div','lc-steps'),detail=pane.querySelector('.lc-detail');
  // What the button says is what the press means; it acts on what Local LLM holds when pressed (F19).
  const on=!m.allowed;
  steps.append(btn(m.allowed?'Stop offering it':'Offer it',m.allowed?'lc-danger':'lc-primary',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   const now=await freshModel(m);
   if(now.allowed===on)return note(t(on?'It was already offered.':'It was already not offered.'));
   await setAllowed(now,on);}))));
  if(!m.isDefault)steps.append(btn('Make it the default','',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   const now=await freshModel(m);
   if(now.isDefault)return note(t('It was already the default.'));
   overview=await call('llm_admin_set_models',{default:now.model,...(now.allowed?{}:{allowed:[...allowedNow(),now.model]}),language:ctx.locale()});
   draw();told();note(t('Saved'));}))));
  // Whether it may act in the person's Terminal (release 0.3 #4): none may until chosen here.
  const acts=!m.acts;
  if(m.tools!==false||m.acts)steps.append(btn(m.acts?'Stop letting it act':'Let it act in the Terminal','',()=>run(()=>pending(stepsOf(steps),detail,async()=>{
   const now=await freshModel(m);
   if(now.acts===acts)return note(t(acts?'It was already allowed to act.':'It was already not allowed to act.'));
   // Its name may be kept with or without Ollama's :latest (plain).
   const list=(overview.acting||[]).filter(name=>plain(name)!==plain(now.model));if(acts)list.push(now.model);
   overview=await call('llm_admin_set_models',{acting:list,language:ctx.locale()});draw();told();note(t('Saved'));}))));
  detail.append(steps,el('p','lc-status',t('A model that may act can open pages, set parameters and use controls in the person’s Terminal; they allow each change on a card there.')));
  return drawn(stepsOf(steps));
 }
 const actsText=m=>m.tools===false?t("No: its server says it can't use tools"):!m.acts?t('No'):overview?.actions==='off'?t('Yes, but acting is off in Settings'):t('Yes');
 // The model as Local LLM holds it now: read again before a switch acts (F19).
 async function freshModel(m){
  await fresh();
  const now=modelRows().find(r=>r.server_id===m.server_id&&r.model===m.model);
  if(!now)throw Error(say('That model is not on this computer now.'));
  return now;
 }
 const allowedNow=()=>{const rows=modelRows();return overview?.allowed?.length?overview.allowed.slice():rows.map(r=>r.model);};
 async function setAllowed(m,on){
  let list=allowedNow().filter(name=>name!==m.model);
  if(on)list.push(m.model);
  if(!list.length)throw Error(t('Offer at least one model.'));
  const all=modelRows().map(r=>r.model);
  if(all.every(name=>list.includes(name)))list=[];  // every model found: no narrower list
  overview=await call('llm_admin_set_models',{allowed:list,language:ctx.locale()});draw();told();note(t('Saved'));
 }

 // ---- now: answers writing and waiting ------------------------------------------------------------------------------
 const now=kit.mountListDetail(holders.now,option({name:'admin-now',label:t('Now'),filter:t('Search'),
  columns:[{key:'name',label:t('Who'),value:nameOf,text:nameOf},{key:'state',label:t('State'),below:true,value:r=>r.state,text:r=>runText(r)}],
  key:r=>r.run,itemName:nameOf,sort:{key:'state',descending:true},redraw:'always',empty:t('Nothing is running.'),
  detail:(r,pane)=>{
   pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(nameOf(r))}</h3>${kit.fieldsMarkup([{label:t('Answer'),fields:[
    {label:t('State'),value:runText(r)},{label:t('Model'),value:r.model},{label:t('Server'),value:r.server},
    {label:t('Came'),value:via(r.via)}]}],{locale:ctx.locale()})}</div>`;
   const detail=pane.querySelector('.lc-detail'),stop=btn('Stop it','lc-danger',()=>run(()=>pending([stop],detail,async()=>{
    await call('llm_admin_stop',{run:r.run});note(t('Stopped'));await load();})));
   detail.append(stop);
   return drawn([stop]);
  }}));
 const runText=r=>r.state==='waiting'?f('Waiting · {0} ahead · {1} s',r.ahead??0,r.seconds??0):f('Writing · {0} s',r.seconds??0);
 const via=v=>({network:t('This network'),pipeline:t('Through Plaza'),'this-computer':t('This computer')}[v]||v||'');

 // ---- people: who has used it --------------------------------------------------------------------------------------
 const kindText=k=>({device:t('Paired device'),account:t('Plaza account'),computer:t('This computer')}[k]||k);
 const peopleList=kit.mountListDetail(holders.people,option({name:'admin-people',label:t('People'),filter:t('Search people'),
  columns:[{key:'name',label:t('Name'),value:nameOf,text:nameOf},{key:'last',label:t('Last used'),sort:'time',below:true,value:p=>iso(p.last),text:p=>when(p.last)},
   {key:'month',label:t('Questions this month'),sort:'number',hidden:true}],
  key:p=>p.person,itemName:nameOf,sort:{key:'last',descending:true},redraw:'always',empty:t('Nobody has asked yet.'),
  detail:(p,pane)=>drawPerson(p,pane)}));
 function drawPerson(p,pane){
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(nameOf(p))}</h3>${kit.fieldsMarkup([{label:t('About'),fields:[
   {label:t('Kind'),value:kindText(p.kind)},{label:t('Came'),value:via(p.via)},{label:t('First used'),value:when(p.first)},
   {label:t('Last used'),value:when(p.last)},{label:t('Questions this month'),value:String(p.month)},
   {label:t('Conversations kept'),value:String(p.conversations)}]}],{locale:ctx.locale()})}</div>`;
  const detail=pane.querySelector('.lc-detail');
  if(confirm===p.person){
   const row=el('div','lc-confirm');
   row.append(el('span',null,f("Delete {0}'s {1} conversations? This can't be undone. The log keeps its entries.",nameOf(p),p.conversations)),
    btn('Delete','lc-danger',()=>run(()=>pending(stepsOf(row),detail,async()=>{const done=await call('llm_admin_delete_person',{person:p.person,confirm:true});confirm=null;
     note(f('Deleted {0} conversations.',done.deleted));await loadPeople();}))),
    btn('Cancel','',()=>{confirm=null;peopleList.redraw();}));
   detail.append(row);
  }else detail.append(btn('Delete history','lc-danger',()=>{confirm=p.person;peopleList.redraw();}));
  return drawn(stepsOf(detail));
 }

 // ---- presets: the prompts people choose for a conversation, with their own temperature and answer length -----------
 const presetValue=p=>[p.temperature==null?t("The model's own"):String(p.temperature),
  p.length?f('{0} tokens at most',p.length):t('As long as the model allows')].join(' · ');
 const presetList=kit.mountListDetail(holders.presets,option({name:'admin-presets',label:t('Presets'),filter:t('Search presets'),
  columns:[{key:'name',label:t('Name'),value:p=>p.draft?t('New preset'):p.name},{key:'updated',label:t('Changed'),sort:'time',below:true,
   value:p=>iso(p.updated),text:p=>p.draft?'':presetValue(p)}],
  key:p=>p.draft?NEW_PRESET:p.id,itemName:p=>p.draft?t('New preset'):p.name,search:p=>p.draft?'':p.name+' '+p.prompt,
  sort:{key:'name'},redraw:'choice',empty:t('No presets yet.'),detail:(p,pane)=>drawPreset(p,pane)}));
 const newPreset=btn('New preset','',()=>{drafting=true;presetList.update(presetRows());presetList.select(NEW_PRESET);});
 presetList.panes.extra.append(newPreset);
 const presetRows=()=>drafting?[{draft:true,name:'',prompt:'',temperature:null,length:null,updated:Date.now()/1000+86400},...presets]:presets.slice();
 function field(kind,label,value,extra={}){
  const input=el(kind==='textarea'?'textarea':'input',kind==='textarea'?'lc-input':'lc-box');
  if(kind!=='textarea')input.type=kind;
  Object.assign(input,extra);input.value=value==null?'':String(value);input.setAttribute('aria-label',label);
  const box=el('label','lc-field-group');box.append(el('span','lc-label',label),input);
  return [box,input];
 }
 function drawPreset(p,pane){
  const detail=el('div','lc-detail');
  detail.append(el('h3',null,p.draft?t('New preset'):p.name));
  const [nameBox,name]=field('text',t('Name'),p.name,{maxLength:40});
  const [promptBox,prompt]=field('textarea',t('Prompt'),p.prompt,{maxLength:4000,rows:6});
  const [heatBox,heat]=field('number',t('Temperature'),p.temperature,{min:0,max:2,step:0.1,placeholder:t("The model's own")});
  const [lengthBox,length]=field('number',t('Answer length'),p.length,{min:64,max:32768,step:64,placeholder:t('As long as the model allows')});
  heatBox.append(el('small','lc-status',t('0 to 2; empty: the model’s own.')));
  lengthBox.append(el('small','lc-status',t('64 to 32768 tokens; empty: as long as the model allows.')));
  const pair=el('div','lc-setup');pair.append(heatBox,lengthBox);
  const steps=el('div','lc-steps');
  const save=btn('Save','lc-primary',()=>run(()=>pending(stepsOf(steps),detail,()=>savePreset(p,{name:name.value,prompt:prompt.value,
   temperature:heat.value.trim()===''?null:Number(heat.value),length:length.value.trim()===''?null:Math.round(Number(length.value))}))));
  steps.append(save);
  if(p.draft)steps.append(btn('Cancel','lc-ghost',()=>{drafting=false;presetList.update(presetRows());}));
  else if(confirm==='preset:'+p.id){
   const row=el('div','lc-confirm');
   row.append(el('span',null,f('Delete the preset {0}? Conversations that use it keep their own system prompt.',p.name)),
    btn('Delete','lc-danger',()=>run(()=>pending(stepsOf(row),detail,async()=>{
     presets=(await call('llm_admin_preset_delete',{id:p.id,confirm:true})).presets;confirm=null;presetList.update(presetRows());
     ctx.presetsChanged?.();note(t('Deleted'));}))),
    btn('Cancel','',()=>{confirm=null;presetList.redraw();}));
   steps.append(row);
  }else steps.append(btn('Delete preset','lc-danger',()=>{confirm='preset:'+p.id;presetList.redraw();}));
  detail.append(nameBox,promptBox,pair,steps);
  pane.replaceChildren(detail);
  return drawn(stepsOf(steps));
 }
 async function savePreset(p,values){
  const got=await call('llm_admin_preset_save',{...(p.draft?{}:{id:p.id}),...values});
  presets=got.presets;drafting=false;presetList.update(presetRows());presetList.select(got.saved);
  ctx.presetsChanged?.();note(t('Saved'));
 }
 async function loadPresets(){
  const stop=presetList.wait(t('Loading… {0} s'));
  try{presets=(await call('llm_admin_presets',{})).presets;}finally{stop();}
  presetList.update(presetRows());
 }

 // ---- library: the office library's collections, read from the folder set in Retis MAS Manager -----------------------
 const libraryList=kit.mountListDetail(holders.library,option({name:'admin-library',label:t('Collections'),filter:t('Search collections'),
  columns:[{key:'collection',label:t('Collection')},{key:'at',label:t('Read'),sort:'time',below:true,value:c=>iso(c.at),
   text:c=>ctx.count(c.files,'file')+' · '+f('{0} ready',c.ready)+(c.at?' · '+when(c.at):'')}],
  key:c=>c.collection,itemName:c=>c.collection,sort:{key:'collection'},redraw:'choice',empty:t('No collections yet.'),
  load:c=>call('llm_admin_library',{collection:c.collection}),detail:(c,pane,{data})=>drawCollection(c,pane,data)}));
 const readAgain=btn('Read again','',()=>run(()=>pending([readAgain],libraryList.panes.extra,async()=>{
  library=await call('llm_admin_library_read',{});drawLibrary();libraryTick();})));
 const libraryNote=el('div','lc-status');
 libraryList.panes.extra.append(readAgain,libraryNote);
 const fileState=s=>({ready:t('ready'),waiting:t('Waiting to be read'),error:t('error'),reading:t('Reading…')}[s]||s||'');
 function drawCollection(c,pane,data){
  const files=data?.files||[];
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(c.collection)}</h3>${kit.fieldsMarkup([{label:t('About'),fields:[
   {label:t('Files'),value:String(c.files)},{label:t('Ready'),value:String(c.ready)},{label:t('Passages'),value:String(c.passages)},
   {label:t('Read'),value:when(c.at)}]}],{locale:ctx.locale()})}</div>`;
  const detail=pane.querySelector('.lc-detail'),table=el('div','lc-files-table');
  // list-detail: none, the files of the chosen collection, each with how it was read
  for(const file of files){
   const row=el('div','lc-file-row');
   row.append(el('span','lc-file-name',file.path),el('span','lc-file-state',fileState(file.state)+(file.passages?' · '+ctx.count(file.passages,'passage'):'')),
    ...(file.note?[el('span','lc-note lc-error',say(file.note))]:[]));
   table.append(row);
  }
  detail.append(el('h4','lc-label',t('Files')),table);
 }
 function drawLibrary(){
  const l=library||{};
  const lines=[[t('Folder'),l.folder||t('Not set')],[t('Embedding model'),l.embedding_model||t('Not set')],
   [t('Local AssetStorage'),l.storage?t('Found'):t('Not found')]];
  libraryNote.replaceChildren(...lines.map(([label,value])=>{const p=el('p',null);p.append(el('strong',null,label+' '),document.createTextNode(value));return p;}),
   ...(l.reading?[el('p',null,f('Reading {0}',l.progress||''))]:[]),
   ...(l.note?[el('p','lc-error',say(l.note))]:[]),
   ...(l.read_at?[el('p',null,t('Read')+' '+when(l.read_at))]:[]),
   el('p',null,t('The folder and the embedding model are set in Retis MAS Manager (Local LLM settings).')));
  readAgain.disabled=!!l.reading||!l.folder;
  libraryList.update(l.collections||[]);
  ctx.libraryChanged?.();
 }
 async function loadLibrary(){
  const stop=libraryList.wait(t('Loading… {0} s'));
  try{library=await call('llm_admin_library',{});}finally{stop();}
  drawLibrary();libraryTick();
 }
 // While the library is being read and its section shows, it is read again every 3 seconds.
 function libraryTick(){clearTimeout(libraryTimer);if(disposed||section!=='library'||box.hidden||!library?.reading)return;
  libraryTimer=setTimeout(()=>run(async()=>{library=await call('llm_admin_library',{});drawLibrary();libraryTick();}),3000);}

 // ---- the log: on or off, how long, its entries, and an export -----------------------------------------------------
 const logList=kit.mountListDetail(holders.log,option({name:'admin-log',label:t('Log'),filter:t('Search the log'),
  columns:[{key:'name',label:t('Who'),value:nameOf,text:nameOf},{key:'at',label:t('When'),sort:'time',below:true,value:e=>iso(e.at),text:e=>when(e.at)+' · '+e.model}],
  key:e=>String(e.id),itemName:e=>nameOf(e)+' '+when(e.at),sort:{key:'at',descending:true},
  search:e=>[nameOf(e),e.model,e.server,when(e.at)].join(' '),redraw:'choice',
  empty:t('The log is empty.'),load:e=>call('llm_admin_log_entry',{id:e.id}),detail:(e,pane,{data})=>drawEntry(pane,data)}));
 // "Turn the log on" turns it on, whatever another page did meanwhile: Local LLM's state is read first, and a log
 // already in that state is left as it is, and said so (F19).
 const logSwitch=btn('','',()=>{const want=!(overview?.log?.on);run(()=>pending([logSwitch,...stepsOf(logDays)],logList.panes.extra,async()=>{
  await fresh();
  if(overview?.log?.on===want)return note(t(want?'The log was already on.':'The log was already off.'));
  await setting({log_on:want});}));}),
  logDays=el('div','lc-steps'),logNote=el('p','lc-status');
 let dayButtons=[];
 const exportButton=btn('Export','',()=>run(()=>exportLog(0))),olderButton=btn('Older entries','lc-ghost',()=>run(()=>loadLog(true)));
 const logTools=el('div','lc-steps');logTools.append(logSwitch,exportButton,olderButton);
 logList.panes.extra.append(logTools,logDays,logNote);
 function drawEntry(pane,e){
  exported=null;
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(nameOf(e))} · ${kit.escapeHTML(when(e.at))}</h3>${kit.fieldsMarkup([
   {label:t('About'),fields:[{label:t('Model'),value:e.model},{label:t('Server'),value:e.server},{label:t('Came'),value:via(e.via)},
    {label:t('State'),value:t(e.state)},{label:t('Seconds'),value:String(e.seconds)}]},
   {label:t('Question'),fields:[{label:'',value:e.question,wide:true}]},
   {label:t('Answer'),fields:[{label:'',value:e.answer||'—',wide:true}]}],{locale:ctx.locale()})}</div>`;
 }
 async function exportLog(part){
  const pane=logList.panes.detail;
  const line=kit.waitingLine(pane,t('Loading… {0} s'),ctx.locale());
  let got;try{got=await call('llm_admin_export',{part});}finally{line.stop();}
  exported=got;
  const head=el('div','lc-detail');
  head.append(el('h3',null,got.filename),el('p','lc-status',f('{0} entries · part {1} of {2}',got.count,got.part+1,got.parts)),
   el('p','lc-status',t('This window cannot save files: select the text and copy it into a file with this name.')));
  const steps=el('div','lc-steps');
  if(got.part>0)steps.append(btn('Previous part','',()=>run(()=>exportLog(got.part-1))));
  if(got.part+1<got.parts)steps.append(btn('Next part','',()=>run(()=>exportLog(got.part+1))));
  steps.append(btn('Close','lc-ghost',()=>{exported=null;logList.redraw();}));
  // original-format: the exported file is CSV, which is what the owner keeps
  const text=el('div','lc-original',got.text);
  head.append(steps,text);pane.replaceChildren(head);
 }

 // ---- settings ------------------------------------------------------------------------------------------------------
 const settingsList=kit.mountListDetail(holders.settings,option({name:'admin-settings',label:t('Settings'),filter:t('Search settings'),
  columns:[{key:'name',label:t('Setting')},{key:'value',label:t('Value'),below:true,value:s=>valueText(s)}],
  key:s=>s.id,itemName:s=>s.name,sort:false,redraw:'always',detail:(s,pane)=>drawSetting(s,pane)}));
 // A choice (phase 4, whether answers use tools) shows its option's name in the page's language, as Local LLM gave it.
 const named=(s,value)=>(s.options||[]).find(option=>option.value===value)?.name??String(value);
 const valueText=s=>s.type==='boolean'?(s.value?t('On'):t('Off')):s.type==='choice'?named(s,s.value):String(s.value);
 function drawSetting(s,pane){
  pane.innerHTML=`<div class="lc-detail"><h3>${kit.escapeHTML(s.name)}</h3>${kit.fieldsMarkup([{label:'',fields:[
   {label:t('Now'),value:valueText(s)},{label:t('Default'),value:s.type==='boolean'?(s.default?t('On'):t('Off')):s.type==='choice'?named(s,s.default):String(s.default)},
   {label:t('About'),value:s.description,wide:true}]}],{locale:ctx.locale()})}</div>`;
  const steps=el('div','lc-steps'),detail=pane.querySelector('.lc-detail');
  const choices=s.type==='boolean'?[true,false]:s.type==='choice'?(s.options||[]).map(option=>option.value):STEPS[s.id]||[];
  for(const value of choices){
   const label=s.type==='boolean'?(value?t('On'):t('Off')):s.type==='choice'?named(s,value):String(value);
   const button=btn('', value===s.value?'lc-on':'',()=>run(()=>pending(stepsOf(steps),detail,()=>setting({[s.id]:value}))));button.textContent=label;
   steps.append(button);
  }
  detail.append(steps,el('p','lc-status',t('In effect at once. Model server addresses are set in Retis MAS Manager.')));
  return drawn(stepsOf(steps));
 }
 async function setting(values){overview=await call('llm_admin_settings',{values,language:ctx.locale()});draw();note(t('Saved'));told();}
 // The chat page's log notice follows what Local LLM says (F3).
 // So does its model picker, when the models found or offered changed (#1095).
 let modelsSaid=null;
 const told=()=>{
  if(typeof overview?.log?.on==='boolean')ctx.logChanged?.(overview.log.on);
  const said=JSON.stringify([overview?.servers?.map(s=>[s.id,s.models.map(m=>[m.model,m.allowed])]),overview?.default]);
  if(modelsSaid!==null&&said!==modelsSaid)ctx.modelsChanged?.();
  modelsSaid=said;
 };

 // ---- loading and drawing -------------------------------------------------------------------------------------------
 const iso=seconds=>seconds?new Date(seconds*1000).toISOString():null;
 // What Local LLM holds now (models, the log, the settings, what is running), drawn at once.
 async function fresh(){overview=await call('llm_admin_overview',{language:ctx.locale()});draw();told();}
 // A section shown again reads again, with its waiting line in its own list.
 async function reread(list){
  const stop=list.wait(t('Loading… {0} s'));
  try{await fresh();}finally{stop();}
 }
 async function load(refresh=false){
  const stop=models.wait(t('Loading… {0} s'));
  try{overview=await call('llm_admin_overview',{refresh,language:ctx.locale()});}finally{stop();}
  draw();told();
  if(section==='people')await loadPeople();
  if(section==='presets')await loadPresets();
  if(section==='library')await loadLibrary();
  if(section==='log')await loadLog(false);
 }
 async function loadPeople(){
  const stop=peopleList.wait(t('Loading… {0} s'));
  try{people=(await call('llm_admin_people',{})).people;}finally{stop();}
  peopleList.update(people);
 }
 async function loadLog(older){
  const stop=logList.wait(t('Loading… {0} s'));
  let got;
  try{got=await call('llm_admin_log',older&&entries.length?{before:entries[entries.length-1].id}:{});}finally{stop();}
  entries=older?entries.concat(got.entries):got.entries;more=got.more;
  logList.update(entries);drawLogTools(got);
 }
 function drawLogTools(got){
  const log=overview?.log||{on:got?.on,days:got?.days};
  logSwitch.textContent=log.on?t('Turn the log off'):t('Turn the log on');logSwitch.className=log.on?'lc-danger':'lc-primary';
  drawn(dayButtons)();dayButtons=[];
  logDays.replaceChildren(el('span','lc-label',t('Keep')));
  for(const days of STEPS.log_days){const b=btn('',days===log.days?'lc-on':'',()=>run(()=>pending([logSwitch,...stepsOf(logDays)],logList.panes.extra,()=>setting({log_days:days}))));
   b.textContent=f('{0} days',days);logDays.append(b);dayButtons.push(b);}
  olderButton.hidden=!more;
  logNote.textContent=log.on?f('On: every question and answer is kept {0} days on this computer.',log.days)
   :t('Off: questions and answers are not kept, beyond each person’s own history.');
 }
 function draw(){
  if(disposed||!overview)return;
  for(const id of SECTIONS){tabs[id].className=id===section?'lc-on':'';holders[id].hidden=id!==section;}
  bar.replaceChildren(...SECTIONS.map(id=>{tabs[id].textContent=t(NAMES[id])+(id==='now'&&overview.now.length?' ('+overview.now.length+')':'');return tabs[id];}),el('span','lc-spacer'),refresh);
  hint.textContent=t('Which devices may use Local LLM is set in Retis MAS Manager (Sharing).');
  models.update(modelRows());
  foundNote.textContent=foundText();
  const total=modelRows().filter(r=>!r.missing).length,offered=modelRows().filter(r=>r.allowed&&!r.missing).length;
  offeredNote.textContent=overview.allowed.length?f('{0} of {1} models offered.',offered,total):t('Every model found is offered.');
  everyModel.hidden=!overview.allowed.length;
  now.update(overview.now);
  settingsList.update(overview.settings);
  drawLogTools(null);
 }
 // Showing a section reads its state again (F19): an admin page shows what Local LLM holds, not what it last read.
 function show(id){
  section=SECTIONS.includes(id)?id:'models';draw();
  clearTimeout(timer);clearTimeout(libraryTimer);
  if(section==='models')run(()=>reread(models));
  if(section==='settings')run(()=>reread(settingsList));
  if(section==='people')run(()=>loadPeople());
  if(section==='presets')run(()=>loadPresets());
  if(section==='library')run(()=>loadLibrary());
  if(section==='log')run(async()=>{await reread(logList);await loadLog(false);});
  if(section==='now')run(async()=>{try{await reread(now);}finally{tick();}});
 }
 // While Now shows, it is read again every 2 seconds.
 function tick(){clearTimeout(timer);if(disposed||section!=='now'||box.hidden)return;timer=setTimeout(()=>run(async()=>{
  try{overview=await call('llm_admin_overview',{language:ctx.locale()});draw();}finally{tick();}}),2000);}
 return {
  load:()=>load(false),show,
  relabel(){draw();},
  // The admin tab shown again: its section reads again (F19).
  shown(on){if(on&&overview)show(section);else{clearTimeout(timer);clearTimeout(libraryTimer);}},
  dispose(){disposed=true;clearTimeout(timer);clearTimeout(libraryTimer);
   for(const list of [models,now,peopleList,presetList,libraryList,logList,settingsList])list.dispose();},
 };
}
globalThis.phemacastLocalChatAdmin=Object.freeze({mount});
})();
