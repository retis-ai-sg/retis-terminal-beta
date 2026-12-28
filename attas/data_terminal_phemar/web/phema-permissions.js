import {ui,applyUI,setUIText,label,message,resolvedLocale} from './i18n.js';
const EFFECTS={read:'Reads data',generate:'Generates content',action:'Runs when you load it',send:'Sends data',payment:'Makes a payment'};
// "Private data" read as vague; private here is the viewer's own data the link carries.
const CLASSES={public:'Public data',private:'Your own data',confidential:'Confidential data'};
/** Where a link's request goes, by the agent's Plaza name: a data request sends only the symbols. */
function destination(ref,data){
 const target=ref.target||{},name=typeof target.agentId==='string'?data.agentNames?.[target.agentId]:null;
 // An agent the viewer chooses on the page ({"$param": …}); Plaza checks it when the link runs.
 if(target.agentId&&typeof target.agentId==='object')return label('Sends its inputs to the agent you choose on the page');
 // A program running on this computer, such as Local RSS, is never on Plaza: the inputs stay here.
 if(typeof target.agentId==='string'&&(data.localAgents||[]).includes(target.agentId)){
  // A program another computer shares with this device: the inputs go to that computer.
  const computer=data.pairedComputers?.[target.agentId];
  if(computer){
   if(target.pulse==='data_fetch')return name?label('Asks {0} on {1} for data; only the symbols are sent',name,computer):label('Asks a program on {0} for data; only the symbols are sent',computer);
   return name?label('Sends its inputs to {0} on {1}',name,computer):label('Sends its inputs to a program on {0}',computer);
  }
  if(target.pulse==='data_fetch')return name?label('Asks {0} on this computer for data; only the symbols are sent',name):label('Asks a program on this computer for data; only the symbols are sent');
  return name?label('Sends its inputs to {0} on this computer',name):label('Sends its inputs to a program on this computer');
 }
 if(target.pulse==='data_fetch')return name?label('Asks {0} for data; only the symbols are sent',name):label('Asks a data source for data; only the symbols are sent');
 return name?label('Sends its inputs to {0}',name):label('Sends its inputs to an agent on Plaza');
}
/** One plain line per link: the panel it fills, what it does, where it goes, its symbols, its data class and its points ceiling. */
function plainLine(node,ref,rule,data){
 const titles=data.panelTitles||{},title=titles[node.path?node.path+'/'+ref.id:ref.id]||titles[ref.id]||ref.id;
 const bound=value=>typeof value?.$param==='string'?data.parameters?.[value.$param.replace(/^\//,'')]:value;
 const symbols=[bound(ref.inputs?.model_request?.instruments)].flat().filter(s=>typeof s==='string'&&s);
 const points=Number(rule?.maxPoints)||0;
 return [label(title),label(EFFECTS[rule?.effect]||'Undeclared'),destination(ref,data),...(symbols.length?[label('Symbols: {0}',symbols.join(', '))]:[]),label(CLASSES[rule?.classification]||CLASSES.private),points?label('Up to {0} points each time it runs',points):label('Free')].join(' · ');
}
// Where a link sends what (release 0.3.1 N4): its agent with the page fields it sends, the sources it drew from, the
// vendor an own-key fetch goes to and the AI companies its agent names, each with its place. Names go through the
// layout's own translations when the dialog is drawn (applyUI with the Browser's data-phema-ui).
function placeOf(place){
 if(place?.kind==='paired')return message('Paired computer {0}',place.name||'');
 if(place?.kind==='site')return message('The site {0}',place.name||'');
 return message('This computer');
}
const at=(place,agent,data)=>{const name=agent?data.agentNames?.[agent]:'';return name?message('{0} · {1}',placeOf(place),message(name)):placeOf(place);};
function fieldsOf(fields,data,locale){
 const names=[...new Set((fields||[]).map(f=>f.param?data.parameterTitles?.[f.param]||f.param:f.key).filter(Boolean))];
 // One message whose parts each translate: 股票代號、期間.
 return names.length?message(names.map((_,i)=>'{'+i+'}').join(/^(zh|ja)/.test(locale)?'、':', '),...names.map(n=>message(n))):null;
}
function routeLine(route,data,locale){
 if(route.to==='agent'){
  if(route.place?.kind==='chosen')return label('Sends its inputs to the agent you choose on the page');
  const fields=fieldsOf(route.fields,data,locale);
  return fields?label('Sends {0} to {1}',fields,at(route.place,route.agentId,data)):label('Sends its inputs to {0}',at(route.place,route.agentId,data));
 }
 if(route.to==='source')return label('{0} · {1}',message('Data source'),at(route.place,route.agentId,data));
 if(route.to==='vendor')return label('Sends its inputs to {0}',(route.hosts||[]).join(', '));
 if(route.to==='ai')return label('AI company: {0}',(route.names||[]).join(', '));
 return '';
}
// A link's exact inputs as labelled fields, never JSON: a page setting by its title, a fixed value as plain text.
const plain=value=>value===null||value===undefined?'':['string','number','boolean'].includes(typeof value)?String(value)
 :Array.isArray(value)?value.map(plain).filter(Boolean).join(', '):typeof value?.id==='string'?[value.id,value.version].filter(Boolean).join(' '):Object.keys(value).join(', ');
function inputText(value,data){
 if(typeof value?.$param==='string'){const name=value.$param.replace(/^\//,'').split('/')[0];return message(data.parameterTitles?.[name]||name);}
 if(value&&typeof value==='object'&&!Array.isArray(value)){
  const parts=Object.entries(value).slice(0,12).map(([key,item])=>message('{0}: {1}',key,inputText(item,data)));
  return parts.length?message(parts.map((_,i)=>'{'+i+'}').join('; '),...parts):'';
 }
 return plain(value);
}
function detailRows(rows){
 const list=document.createElement('dl');list.className='phema-permissions-fields';
 for(const [name,values] of rows){if(!values.length)continue;const row=document.createElement('div'),term=document.createElement('dt');term.innerHTML=label(name);row.append(term);
  for(const value of values){const item=document.createElement('dd');item.innerHTML=label('{0}',value);row.append(item);}list.append(row);}
 return list;
}
export async function openPhemaPermissions(id,request,onChange=()=>{},scope=null){
 if(!document.querySelector('link[data-phema-permissions]')){const css=document.createElement('link');css.rel='stylesheet';css.href='/phema-permissions.css';css.dataset.phemaPermissions='';document.head.append(css);}
 const route='/api/instances/'+id+'/permissions',data=await request(route),dialog=document.createElement('dialog');dialog.className='config-dialog phema-permissions';
 dialog.innerHTML=ui`<header class="config-dialog-header"><strong>Phema permissions</strong><button type="button" data-close aria-label="Close">×</button></header><div class="config-dialog-body"><p class="hint" data-trusted hidden>Plaza trusts this layout’s owner and agents, so it loads without approval.</p><div data-scopes></div><label><input type="checkbox" name="private">Allow private data and declared sharing</label><p class="hint" data-private-hint hidden>This layout's panels load only when this box is ticked.</p><p class="hint" data-private-explained hidden>Private data: this item sends what you enter on the page (such as your symbols) or reads data meant only for you. It loads only when private data is allowed.</p><label data-local><input type="checkbox" name="local">Allow declared local network media</label><p role="status"></p></div><footer class="config-dialog-footer"><button type="button" data-revoke>Revoke</button><button type="button" data-approve>Approve</button></footer>`;
 const scopes=dialog.querySelector('[data-scopes]');
 // A program on this computer ships a newer version of this page; its current version loads without approval.
 // The window takes it in place (app.js).
 const update=data.componentUpdate;
 if(typeof update?.key==='string'&&update.key){
  const note=document.createElement('div'),text=document.createElement('p'),take=document.createElement('button');
  note.className='phema-permissions-update';note.setAttribute('role','note');
  text.innerHTML=update.name?label('{0} ships a newer version of this page. The current version loads without approval.',update.name):label('A program on this computer ships a newer version of this page. The current version loads without approval.');
  take.type='button';take.className='button';take.dataset.takeUpdate='';take.innerHTML=label('Update to the current version');
  take.onclick=()=>{dialog.close();(scope||document).dispatchEvent(new CustomEvent('phemacast:update-component-page',{bubbles:true,detail:{key:update.key}}));};
  note.append(text,take);scopes.before(note);
 }
 // The page by its own name, read through its own translations (台灣半導體觀察).
 const locale=scope?resolvedLocale(scope):resolvedLocale(document.documentElement);
 for(const node of data.permissions.nodes){const section=document.createElement('section'),name=document.createElement('strong');name.innerHTML=label(node.path||data.phemaName||'Phema');section.append(name);const list=document.createElement('ul');
  for(const ref of node.references){const li=document.createElement('li'),rule=node.permissions?.references?.find(r=>r.id===ref.id);li.innerHTML=plainLine(node,ref,rule,data);
   const routes=data.routes?.[node.path?node.path+'/'+ref.id:ref.id]||[];
   if(routes.length){const where=document.createElement('div');where.className='phema-permissions-routes';where.dataset.routes='';
    for(const route of routes){const line=routeLine(route,data,locale);if(!line)continue;const p=document.createElement('p');p.innerHTML=line;where.append(p);}li.append(where);}
   list.append(li);}
  for(const flow of node.permissions?.dataFlows||[]){const li=document.createElement('li');li.textContent=flow.from+(flow.path||'/*')+' → '+flow.to;list.append(li);}
  for(const origin of [...node.permissions?.mediaOrigins||[],...node.permissions?.localOrigins||[]]){const li=document.createElement('li');li.textContent=origin;list.append(li);}
  for(const req of node.permissions?.requirements||[]){const li=document.createElement('li');li.textContent=req.id+' · '+req.effect+' · '+req.fields.join(', ');list.append(li);}
 section.append(list);scopes.append(section);
 }
 // The exact links and bindings the Terminal checks stay one click away, as labelled fields (release 0.3.1 N4).
 const details=document.createElement('details'),heading=document.createElement('summary');heading.innerHTML=label('Details');details.append(heading);
 for(const node of data.permissions.nodes)for(const ref of node.references){
  const titles=data.panelTitles||{},title=titles[node.path?node.path+'/'+ref.id:ref.id]||titles[ref.id]||ref.id,target=ref.target||{},head=document.createElement('strong');
  head.innerHTML=label(title);details.append(head);
  // An agent chosen on the page has no name until it is chosen; the line above says so.
  const agent=typeof target.agentId==='string'?message(data.agentNames?.[target.agentId]||target.agentId.replace(/^local-/,'')):'';
  details.append(detailRows([['Agent',agent?[agent]:[]],['Operation',[target.pulse||target.operation||ref.kind].filter(Boolean)],
   ['Parameters',Object.entries(ref.inputs||{}).filter(([,v])=>v!==null&&v!==''&&!(typeof v==='object'&&!Object.keys(v).length)).map(([key,v])=>message('{0}: {1}',key,inputText(v,data)))]]));
 }
 const bound=data.runtimeBindings||{},chosen=Object.entries(bound.sourceSelections||{}),fixed=Object.entries(bound.fieldBindings||{});
 if(chosen.length||fixed.length)details.append(detailRows([['Sources',chosen.map(([key,agent])=>message('{0}: {1}',key,data.agentNames?.[agent]||plain(agent)))],
  ['Parameters',fixed.map(([key,value])=>message('{0}: {1}',key,plain(value)))]]));
 scopes.append(details);
 // Panels classified private load only with private data allowed; a first approval starts ticked, a saved one keeps its choice.
 const needsPrivate=data.permissions.nodes.some(n=>[...(n.permissions?.references||[]),...(n.permissions?.requirements||[])].some(r=>r.classification!=='public'));
 dialog.querySelector('[name=private]').checked=data.approval?!!data.approval.privateData:needsPrivate;dialog.querySelector('[data-private-hint]').hidden=!needsPrivate;
 // What private data is here, beside the box that allows it.
 dialog.querySelector('[data-private-explained]').hidden=!needsPrivate;dialog.querySelector('[name=local]').checked=!!data.approval?.localNetwork;dialog.querySelector('[data-local]').hidden=!data.permissions.nodes.some(n=>n.permissions?.localOrigins?.length);
 // A layout Plaza trusts loads without a saved approval: nothing here to approve or revoke.
 if(data.approval?.basis==='current-plaza-agent-trust'){dialog.querySelector('[data-trusted]').hidden=false;dialog.querySelector('[data-private-hint]').hidden=true;
  dialog.querySelectorAll('[data-revoke],[data-approve]').forEach(b=>{b.hidden=true;});dialog.querySelectorAll('input[type=checkbox]').forEach(c=>{c.disabled=true;});}
 // Its agent views may see (and, if it asks, change) the other open Phemas only with this box ticked: saved at once,
 // apart from the approval, so a layout Plaza trusts asks it too.
 if(data.panelAccess?.declared){
  const row=document.createElement('label'),box=document.createElement('input'),text=document.createElement('span');
  box.type='checkbox';box.name='panels';box.checked=data.panelAccess.allowed===true;
  text.innerHTML=label(data.panelAccess.declared==='readWrite'?'See and change your other panels’ settings':'See your other panels’ settings');
  row.append(box,text);(dialog.querySelector('[name=private]')?.closest('label')||scopes).after(row);
  box.onchange=async()=>{
   box.disabled=true;const status=dialog.querySelector('[role=status]');
   try{await request(route,{method:'POST',body:{panelAccess:box.checked}});setUIText(status,'Saved.');}
   catch(error){box.checked=!box.checked;status.textContent=error.message;}
   finally{box.disabled=false;}
  };
 }
 dialog.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>dialog.close());
 // One decision at a time: until the Terminal has saved it, both buttons and the boxes wait and the dialog says so.
 const status=dialog.querySelector('[role=status]'),controls=()=>dialog.querySelectorAll('[data-revoke],[data-approve],input[type=checkbox]');let busy=false;
 for(const [selector,body,change,working] of [['[data-revoke]',{revoke:true},'revoked','Revoking…'],['[data-approve]',{approve:true,fingerprint:data.fingerprint},'approved','Approving…']])dialog.querySelector(selector).onclick=async()=>{
  if(busy)return;busy=true;
  const choices={privateData:dialog.querySelector('[name=private]').checked,localNetwork:dialog.querySelector('[name=local]').checked};
  controls().forEach(c=>{c.disabled=true;});dialog.setAttribute('aria-busy','true');setUIText(status,working);
  try{await request(route,{method:'POST',body:{...body,...choices}});dialog.close();onChange(change);}
  catch(error){status.textContent=error.message;}
  finally{busy=false;dialog.removeAttribute('aria-busy');if(dialog.open)controls().forEach(c=>{c.disabled=false;});}
 };
 // Panel names read as in the Browser they belong to: its language and its layout's own translations.
 if(scope){dialog.dataset.uiLocale=scope.dataset.uiLocale||'';dialog.dataset.phemaUi=scope.dataset.phemaUi||'{}';}
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});applyUI(dialog);dialog.showModal();
}
