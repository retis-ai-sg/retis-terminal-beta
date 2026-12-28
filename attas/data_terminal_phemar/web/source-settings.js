// Terminal settings → Data sources. Keys are saved in this Terminal only and are
// sent only to the vendor hosts shown on each row; no agent receives them.
import {ui as html,attribute,label,setUIText} from './i18n.js';
import {redrawKeepingFocus} from './redraw-keeping-focus.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let api,onSaved,rows=null,pending=null,warning='',changes=0;
// Each row's last message and the rows being saved outlive a redraw.
const notes=new Map(),saving=new Set();
const formsOf=id=>document.querySelectorAll(`[data-source-config="${CSS.escape(id)}"]`);
const noteHTML=id=>{const note=notes.get(id);return !note?'':note.key?label(note.key):esc(note.text);};

function status(source){
 if(!source.accessible)return 'Not accessible';
 if(source.deviceFetch)return 'Fetched by this Terminal · no key';
 return source.credential==='none'?'Public · no key required':'Ready to request';
}

// What the source says about its key, such as the vendor plan it must come from, in the Terminal's language (setLocale
// puts it on <html lang>) where the source publishes it (that language tag, else the same language), else as the source
// wrote it.
function keyNote(source){
 const all=source.keyNoteTranslations&&typeof source.keyNoteTranslations==='object'?source.keyNoteTranslations:{};
 const locale=String(document.documentElement.lang||'').toLowerCase(),language=locale.split('-')[0],tags=Object.keys(all);
 const tag=tags.find(tag=>tag.toLowerCase()===locale)||tags.find(tag=>tag.toLowerCase().split('-')[0]===language);
 const text=(tag&&all[tag])||source.keyNote;
 return text?`<small class="source-key-note">${esc(text)}</small>`:'';
}

// What the source says it gives, in the Terminal's language where the source publishes it, else as it wrote it
// (release 0.3.1 N9). zh-TW and zh-Hant are one language here, as zh-CN and zh-Hans are.
const SAME={'zh-tw':'zh-hant','zh-hk':'zh-hant','zh-mo':'zh-hant','zh-cn':'zh-hans','zh-sg':'zh-hans'};
function described(source){
 const all=source.descriptionTranslations&&typeof source.descriptionTranslations==='object'?source.descriptionTranslations:{};
 const one=tag=>{const lower=String(tag||'').toLowerCase();return SAME[lower]||lower;};
 const locale=one(document.documentElement.lang),tags=Object.keys(all);
 const tag=tags.find(tag=>one(tag)===locale)||(locale.startsWith('zh')?null:tags.find(tag=>one(tag).split('-')[0]===locale.split('-')[0]));
 return (tag&&all[tag])||source.description||'';
}

// A device source takes no key: this Terminal fetches it from the vendor itself, from this device.
function deviceFields(source){
 if(!source.deviceFetching)return html`<p>${label('Fetched by Retis Terminal on iPhone or iPad, from the device itself.')}</p>`;
 const hosts=source.vendorHosts.join(', ');
 if(!source.hostMoved)return html`<p>${label('This Terminal fetches this source straight from {0}, with no key.',hosts)}</p>`;
 return html`<p>${label('The source now names {0}.',source.publishedHosts.join(', '))}</p><input type="hidden" name="acceptHosts" value="1"><button class="button" type="submit" ${saving.has(source.sourceId)?'disabled':''}>${label('Accept new host')}</button>`;
}

function keyFields(source){
 if(source.deviceFetch)return deviceFields(source);
 if(!source.ownKeySupported)return html`<p>${label(source.credential==='none'?'This source provides public data without a key.':'This source does not publish a vendor API your Terminal can call yet.')}</p>`;
 const hosts=source.vendorHosts.join(', ');
 return html`<details class="manual-connection" ${source.keyConfigured?'':'open'}><summary>Advanced: manual API key connection</summary><label>API key<input type="password" name="apiKey" autocomplete="new-password" value="" aria-label="API key"></label>${keyNote(source)}${source.keyConfigured?html`<small>${label('Saved key: {0} · Leave blank to keep the saved key.',source.maskedKey)}</small>`:source.keyInOtherWindow?html`<small class="source-key-elsewhere">${label('Your key for this source is saved in another Terminal window. Switch to that tab, or enter the key here for this window.')}</small>`:html`<small>${label(source.credential==='required'?'No key configured in this Terminal.':'Optional for this public source.')}</small>`}${hosts?html`<small class="source-vendor-hosts">${label('Sent only to {0}',hosts)}</small>`:''}${source.keyConfigured?html`<label class="source-remove-key"><input type="checkbox" name="removeKey"> Remove saved key</label>`:''}</details>`;
}

function row(source){
 const id=source.sourceId;
 const choice=source.sourceKeySupported?html`<label>Credential choice<select name="mode"><option value="own" ${source.mode==='own'?'selected':''}>Use my key</option><option value="source" ${source.mode==='source'?'selected':''}>Use source key</option></select></label>`:html`<input type="hidden" name="mode" value="own">`;
 return html`<details class="source-config-row" data-source-row="${esc(id)}" data-source-search="${esc((source.name+' '+id+' '+described(source)).toLowerCase())}"><summary><span class="source-config-name" style="min-width:0"><strong>${esc(source.name)}</strong><small title="${esc(described(source)||id)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(described(source)||id)}</small></span><span>${source.ownKeySupported||source.sourceKeySupported?label(source.mode==='source'?'Use source key':'Use my key'):''}</span><span class="source-access-status ${source.accessible?'available':'unavailable'}" ${source.reason?attribute('title',source.reason):''}>${label(status(source))}</span><span class="source-config-icon" aria-label="Configure source" title="Configure source">⚙</span></summary><form data-source-config="${esc(id)}">${choice}<div class="source-key-config" ${source.mode==='source'?'hidden':''}>${keyFields(source)}</div><div class="source-owned-status" ${source.mode==='source'?'':'hidden'}>${label('The source operator’s own key serves the data it owns.')}</div><p class="source-config-reason">${source.reason?label(source.reason):''}</p>${source.ownKeySupported||source.sourceKeySupported?html`<button class="button" type="submit" ${saving.has(id)?'disabled':''}>Save source</button>`:''}<p data-source-feedback role="status">${noteHTML(id)}</p></form></details>`;
}

function showMode(form){
 const shared=form.elements.mode?.value==='source';
 form.querySelector('.source-key-config').hidden=shared;
 form.querySelector('.source-owned-status').hidden=!shared;
}

// What was typed or picked in each open row, read just before a redraw replaces it and put back just after, so a key
// being pasted survives a list that finished loading or Settings drawing again. Nothing is kept once it is back.
function capture(root=document){
 const drafts=new Map();
 for(const form of root.querySelectorAll('[data-source-config]')){
  if(!form.closest('[data-source-row]')?.open||drafts.has(form.dataset.sourceConfig))continue;
  drafts.set(form.dataset.sourceConfig,{apiKey:form.elements.apiKey?.value||'',removeKey:!!form.elements.removeKey?.checked,
   mode:form.elements.mode?.value,manual:!!form.querySelector('.manual-connection')?.open});
 }
 return drafts;
}
function restore(drafts,root=document){
 for(const [id,draft] of drafts)for(const form of root.querySelectorAll(`[data-source-config="${CSS.escape(id)}"]`)){
  form.closest('[data-source-row]').open=true;
  const manual=form.querySelector('.manual-connection');if(manual&&draft.manual)manual.open=true;
  if(form.elements.apiKey&&form.elements.apiKey.value!==draft.apiKey)form.elements.apiKey.value=draft.apiKey;
  if(form.elements.removeKey)form.elements.removeKey.checked=draft.removeKey;
  if(form.elements.mode?.tagName==='SELECT'&&draft.mode&&form.elements.mode.value!==draft.mode){form.elements.mode.value=draft.mode;showMode(form);}
 }
}

// A row's message and Save button, in the row on screen now (the form that was submitted may have been redrawn).
function tell(id,note){
 if(note)notes.set(id,note);else notes.delete(id);
 for(const form of formsOf(id)){
  form.closest('[data-source-row]').open=true;
  form.querySelector('[data-source-feedback]').innerHTML=noteHTML(id);
  const button=form.querySelector('[type="submit"]');if(button)button.disabled=saving.has(id);
 }
}

function filter(container){
 const query=container.querySelector('[data-source-filter]').value.trim().toLowerCase();
 let count=0;
 for(const item of container.querySelectorAll('[data-source-row]')){item.hidden=!item.dataset.sourceSearch.includes(query);if(!item.hidden)count++;}
 setUIText(container.querySelector('[data-source-count]'),'{0} sources',count);
}

function listHTML(){
 // LLM providers an agent publishes keep their keys the same way, listed after the data sources.
 const data=(rows||[]).filter(r=>r.kind!=='llm'),llm=(rows||[]).filter(r=>r.kind==='llm');
 const llmSection=llm.length?html`<h4 class="source-llm-heading">LLM keys</h4><p class="hint">Keys for the LLM providers agents publish. Each key is sent only to its provider; no agent receives it.</p>`+llm.map(row).join(''):'';
 return data.map(row).join('')+llmSection;
}

function paint(){
 for(const container of document.querySelectorAll('[data-terminal-sources]')){
  const list=container.querySelector('[data-source-list]'),drafts=capture(list);
  // The field in use stays as it is (redraw-keeping-focus.js); the other open rows get back what was typed.
  redrawKeepingFocus(list,listHTML(),()=>{const later=capture(list);queueMicrotask(()=>restore(later,list));return listHTML();});
  restore(drafts,list);
  container.querySelector('[data-source-warning]').textContent=warning;
  filter(container);
 }
}

// A save's own answer is the row as it is now; a list asked for before it arrived no longer replaces it.
function keep(answer){
 changes++;
 const list=rows||[];
 rows=list.some(r=>r.sourceId===answer.sourceId)?list.map(r=>r.sourceId===answer.sourceId?answer:r):[...list,answer];
 paint();
}

async function load(){
 if(pending)return pending;
 const asked=changes;
 pending=(async()=>{
  try{const result=await api('/api/sources');if(asked===changes){rows=result.sources;warning=result.warning||'';}}
  catch(error){warning=error.message;}
  finally{pending=null;}
  paint();
 })();
 return pending;
}

export function sourceSettingsHTML(){
 // Settings drawing again replaces this section: what was typed in it goes back once the new one is on the page.
 const drafts=capture();
 if(!document.querySelector('[data-terminal-sources]'))notes.clear();  // Settings opened afresh
 queueMicrotask(()=>{restore(drafts);load();});
 return html`<section data-terminal-sources><div class="source-list-toolbar"><label>Filter by name<input type="search" data-source-filter autocomplete="off" aria-label="Filter by name"></label><span data-source-count>${rows?label('{0} sources',rows.length):label('Loading sources…')}</span><button type="button" class="button" data-refresh-sources>Refresh</button></div><details class="source-list-help"><summary>How to Use</summary><p>To see prices, use a source that gives price history. Each row says what its source gives and whether it needs your own key; sources on this computer are installed and started in Retis MAS Manager.</p><p>Your keys stay in this Terminal and are sent only to vendor APIs. Agents never receive them.</p><p>Each row names the vendor hosts that receive your key. If a source later names another host, save your key again to allow it.</p><p>Sources with third-party data use your own key. Use source key appears only for data the source’s operator owns.</p></details><div data-source-list>${listHTML()}</div><p data-source-warning role="status">${esc(warning)}</p></section>`;
}

export function installSourceSettings(deps){
 ({api,onSaved}=deps);
 document.addEventListener('input',event=>{if(event.target.matches('[data-source-filter]'))filter(event.target.closest('[data-terminal-sources]'));});
 document.addEventListener('click',event=>{if(event.target.closest('[data-refresh-sources]'))load();});
 document.addEventListener('change',event=>{if(event.target.matches('[data-source-config] select[name="mode"]'))showMode(event.target.form);});
 document.addEventListener('submit',async event=>{
  const form=event.target.closest('[data-source-config]');if(!form)return;
  event.preventDefault();event.stopImmediatePropagation();
  const id=form.dataset.sourceConfig,source=(rows||[]).find(r=>r.sourceId===id);
  if(saving.has(id))return;
  const data=new FormData(form),body={mode:data.get('mode')||'own'};
  if(data.get('acceptHosts'))body.acceptHosts=true;
  else if(data.get('removeKey'))body.removeKey=true;
  else if(body.mode==='own'&&data.get('apiKey')?.trim())body.apiKey=data.get('apiKey').trim();
  // With no key saved, an empty key field would store nothing and still say 已儲存: ask for the key instead.
  if(body.mode==='own'&&!body.apiKey&&!body.removeKey&&!body.acceptHosts&&source?.ownKeySupported&&!source.keyConfigured&&source.mode!=='source'){tell(id,{key:'Paste your key, then save.'});return;}
  saving.add(id);tell(id,{key:'Saving…'});
  try{
   const answer=await api('/api/sources/'+encodeURIComponent(id),{method:'PUT',body});
   for(const shown of formsOf(id))if(shown.elements.apiKey)shown.elements.apiKey.value='';
   // 已儲存 only for what the Terminal's own answer shows: the key there after one was sent, gone after Remove.
   const now=answer&&answer.sourceId===id?answer:null;
   const confirmed=!!now&&(body.apiKey?now.keyConfigured===true:body.removeKey?now.keyConfigured===false:body.acceptHosts?now.hostMoved===false:true);
   saving.delete(id);
   notes.set(id,{key:!confirmed?'The Terminal did not confirm the save. Refresh the list and try again.':body.removeKey?'Key removed.':'Saved.'});
   if(now)keep(now);
   tell(id,notes.get(id));
   onSaved?.();
  }catch(error){saving.delete(id);tell(id,{text:error.message});}
 },true);
}
