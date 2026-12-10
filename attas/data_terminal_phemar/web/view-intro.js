// A view's first-open intro (Alvin, 2026-12-08, gap 11). The view's owner writes a few short steps in its release
// (phemacast's `phemacast:intro` manifest extension); the container's host hands them over for an open view
// (POST /api/agent-views/mounts/{id}/intro). The Terminal shows them once per account, remembers that they were seen
// (view_intros.py), and shows them again from the window's How to Use. An intro is words only: no links or actions.
import {ui as uiHTML,attribute,t,resolvedLocale} from './i18n.js';
import {mountedAgentViews} from './agent-view-renderer-adapter.js';

const SETTLED='phemacast:agent-view-settled';
let api=null,signedIn=()=>false;
const asked=new Map();      // mount id -> its answer (a promise of the intro or null)
const windows=new Map();    // Browser id -> {intro, mountId}
const shown=new Set();      // intro keys shown on this page already, so a view that settles again doesn't repeat it

/** The window's How to Use: shown only for a window whose view publishes an intro. */
export function introButtonHTML(b){
 return uiHTML`<button class="icon-button view-intro-button" data-view-intro="${esc(b.id)}" ${windows.has(b.id)?'':'hidden'} ${attribute('aria-label','How to Use')} ${attribute('title','How to Use')}>?</button>`;
}
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/** The steps in the window's language: its own translation, the same language's other script, else the owner's words. */
export function stepsIn(intro,locale){
 const tag=String(locale||'en'),choices=[tag,tag.startsWith('zh-')?(/Hans|CN|SG/.test(tag)?'zh-Hans':'zh-Hant'):tag.split('-')[0]];
 return intro.steps.map(step=>{
  const found=choices.map(choice=>step.translations?.[choice]).find(Boolean);
  return {title:found?.title||step.title,text:found?.text||step.text};
 });
}

async function introOf(mountId){
 if(!asked.has(mountId))asked.set(mountId,api('/api/agent-views/mounts/'+encodeURIComponent(mountId)+'/intro',{method:'POST',headers:{'X-Phemacast-View-Request':'1'},body:{}})
  .then(answer=>answer?.intro&&Array.isArray(answer.intro.steps)&&answer.intro.steps.length?answer.intro:null).catch(()=>null));
 return asked.get(mountId);
}

/** A view in `node` (a Browser window) settled: learn whether it publishes an intro, and show it if not yet seen. */
export async function noticeView(node){
 const windowNode=node?.closest?.('[data-browser]');if(!api||!windowNode||!signedIn())return;
 const id=windowNode.dataset.browser;
 for(const view of mountedAgentViews(windowNode)){
  const mountId=typeof view.handle?.mountId==='function'?view.handle.mountId():view.handle?.mountId;
  if(!mountId)continue;
  const intro=await introOf(mountId);if(!intro)continue;
  windows.set(id,{intro,mountId});
  windowNode.querySelectorAll(`[data-view-intro="${CSS.escape(id)}"]`).forEach(button=>{button.hidden=false;});
  if(shown.has(intro.key))return;
  shown.add(intro.key);
  let seen=true;
  try{seen=(await api('/api/view-intros/'+intro.key)).seen===true;}catch{/* unknown: don't interrupt with it */}
  if(!seen&&windowNode.isConnected)showIntro(windowNode,intro);
  return;
 }
}

/** The intro over its window: one step at a time, Back, Next and Done; Skip or Escape closes it. Closing it either
 * way records that this account has seen it. */
export function showIntro(windowNode,intro){
 windowNode.querySelector(':scope > .view-intro')?.remove();
 const steps=stepsIn(intro,resolvedLocale(windowNode));let index=0;
 const card=document.createElement('section');card.className='view-intro';card.setAttribute('role','dialog');
 card.setAttribute('aria-modal','false');card.tabIndex=-1;card.dataset.previewExclude='';
 const done=()=>{card.remove();if(api&&signedIn())api('/api/view-intros/'+intro.key,{method:'PUT',body:{}}).catch(()=>{});windowNode.querySelector('[data-view-intro]')?.focus?.();};
 const draw=()=>{
  const step=steps[index],last=index===steps.length-1;
  card.setAttribute('aria-label',step.title);
  card.innerHTML=uiHTML`<div class="view-intro-head"><small>${esc(t('Step {0} of {1}',index+1,steps.length))}</small><button type="button" class="view-intro-skip" data-intro-skip>Skip</button></div><h3>${esc(step.title)}</h3><p>${esc(step.text)}</p><div class="view-intro-actions"><span class="view-intro-dots" aria-hidden="true">${steps.map((_,i)=>`<i class="${i===index?'is-on':''}"></i>`).join('')}</span>${index?uiHTML`<button type="button" class="button subtle" data-intro-back>Back</button>`:''}<button type="button" class="button primary" data-intro-next>${last?esc(t('Done')):esc(t('Next'))}</button></div>`;
  card.querySelector('[data-intro-next]').focus();
 };
 card.addEventListener('click',event=>{
  if(event.target.closest('[data-intro-skip]'))done();
  else if(event.target.closest('[data-intro-back]')){index=Math.max(0,index-1);draw();}
  else if(event.target.closest('[data-intro-next]')){if(index===steps.length-1)done();else{index+=1;draw();}}
 });
 card.addEventListener('keydown',event=>{if(event.key==='Escape'){event.stopPropagation();done();}});
 windowNode.append(card);draw();
 return card;
}

/** `deps`: api and signedIn(). */
export function installViewIntros(deps){
 api=deps.api;signedIn=deps.signedIn||(()=>false);
 document.addEventListener(SETTLED,event=>{noticeView(event.target).catch(()=>{});});
 document.addEventListener('click',event=>{
  const button=event.target.closest('[data-view-intro]');if(!button)return;
  const known=windows.get(button.dataset.viewIntro),node=button.closest('[data-browser]');
  if(known&&node)showIntro(node,known.intro);
 });
}
export const introForTests={windows,asked,shown};
