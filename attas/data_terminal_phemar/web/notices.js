// The notification centre (Alvin, 2026-12-08, gap 10): every notice this Terminal receives, kept in its own store
// (notices.py) per account. Agents on this computer hand theirs over through phemacast's notices contract (Local
// Alerts' firings first); the Terminal's own short pop-ups are kept too. Shown as list and detail with read and unread,
// a filter by source and the keeping time the person sets. The Terminal keeps and shows words only: what each notice
// means stays with the agent that sent it, and nothing here acts on one.
import {ui as uiHTML,attribute,setUIAttribute,t,currentLocale} from './i18n.js';
import {displayDateTime} from './time-display.js';

const ASK_EVERY=60_000;  // how often this window asks the programs on this computer for new notices
let api=null,signedIn=()=>false,show=null,unread=0,timer=null,kitLoad=null,open=null;
// The bars' places and the sort last while this page is open, as Devices on Plaza's do; nothing is stored for them.
const places=new Map([['list-detail.notices',{list:330}]]);
const kept={read:key=>places.get(key)||null,write:(key,value)=>{places.set(key,value);}};

const BELL='<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/></svg>';
const countText=()=>unread>99?'99+':String(unread);

/** The top bar's bell: the notification centre, with how many notices are unread. */
export function noticeBellHTML(){
 return uiHTML`<button class="icon-button notice-bell" data-notices-open aria-haspopup="dialog" ${unread?attribute('aria-label','Notifications, {0} unread',unread):attribute('aria-label','Notifications')} ${attribute('title','Notifications')}>${BELL}<span class="notice-count" data-notice-count ${unread?'':'hidden'}>${esc(countText())}</span></button>`;
}
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/** How many notices are unread, as a badge: on the narrow top bar's More button. */
export function unreadBadgeHTML(){return `<span class="notice-count" data-more-count ${unread?'':'hidden'}>${esc(countText())}</span>`;}

function setUnread(count){
 if(!Number.isFinite(count)||count<0)return;
 unread=count;
 for(const bell of document.querySelectorAll('[data-notices-open]')){
  if(unread)setUIAttribute(bell,'aria-label','Notifications, {0} unread',unread);else setUIAttribute(bell,'aria-label','Notifications');
  const badge=bell.querySelector('[data-notice-count]');if(badge){badge.textContent=countText();badge.hidden=!unread;}
 }
 for(const badge of document.querySelectorAll('[data-more-count]')){badge.textContent=countText();badge.hidden=!unread;}
}

/** Keep one of the Terminal's own notices (what a short pop-up just said), with its detail when it has one. It was on
 * screen, so it is kept as read. */
export function recordNotice(text,level='info',body=''){
 const title=String(text??'').trim();
 if(!api||!title||!signedIn())return;
 api('/api/notices',{method:'POST',body:{title:title.slice(0,200),level,...(body?{body:String(body).slice(0,2000)}:{})}}).then(()=>open?.reload(false)).catch(()=>{});
}

/** Ask the programs on this computer for new notices; say once when some arrived. */
export async function collectNotices(){
 if(!api||!signedIn())return;
 try{
  const answer=await api('/api/notices/collect',{method:'POST',body:{}});
  setUnread(answer.unread);
  if(answer.added>0){show?.(answer.added===1?t('1 new notification.'):t('{0} new notifications.',answer.added));open?.reload(false);}
 }catch{/* The centre still shows what it has; the next round asks again. */}
}

function loadKit(){
 if(!kitLoad){
  if(!document.querySelector('link[data-list-detail-kit]')){const link=document.createElement('link');link.rel='stylesheet';link.href='/kit/list-detail.css';link.dataset.listDetailKit='';document.head.prepend(link);}
  kitLoad=import('/kit/list-detail.mjs').catch(error=>{kitLoad=null;throw error;});
 }
 return kitLoad;
}

const LEVELS={info:'Information',alert:'Alert',warning:'Warning'};
// A notice's words in the interface's language when its agent wrote them in it; its plain words otherwise.
const said=row=>row.translations?.[currentLocale()]||row;
const when=seconds=>seconds?displayDateTime(new Date(seconds*1000).toISOString()):'';
function el(tag,className,text){const node=document.createElement(tag);if(className)node.className=className;if(text!=null)node.textContent=text;return node;}
function button(text,onClick,className='subtle'){const node=el('button','button '+className,t(text));node.type='button';node.onclick=onClick;return node;}

/** The notification centre: the notices beside the chosen one's detail, with read and unread, a filter by source and
 * the keeping time. Every read shows its waiting seconds where its answer goes. */
export async function openNotices(){
 if(open){open.dialog.showModal?.();return open.dialog;}
 const dialog=document.createElement('dialog');dialog.className='points-history notices-dialog';
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>Notifications</h2><small data-notices-summary></small></div><button type="button" data-notices-close aria-label="Close">×</button></header><div class="notices-tools"><button type="button" class="button subtle" data-notices-all-read>Mark all read</button><button type="button" class="button subtle danger" data-notices-clear>Clear all</button><label class="notices-keep"><span>Keep for</span><select data-notices-keep aria-label="Keep notifications for"></select></label></div><p class="notices-status" role="status" data-notices-status></p><div class="notices-body" data-notices-body></div>`;
 document.body.append(dialog);dialog.showModal();
 const $=selector=>dialog.querySelector(selector);
 const body=$('[data-notices-body]'),status=$('[data-notices-status]'),summary=$('[data-notices-summary]'),keep=$('[data-notices-keep]');
 let kit=null,list=null,closed=false,sources=[],showing='',last=null;
 const say=text=>{status.textContent=text||'';};
 const state={dialog,reload:()=>{}};open=state;
 dialog.addEventListener('close',()=>{closed=true;open=null;document.removeEventListener('ui-language:changed',relabel);list?.dispose();dialog.remove();},{once:true});
 dialog.addEventListener('click',event=>{if(event.target.closest('[data-notices-close]'))dialog.close();});
 try{kit=await loadKit();}catch{say(t('This Terminal could not load its list. Reload the page.'));return dialog;}
 if(closed)return dialog;

 // A program on this computer is named as its Retis MAS Manager names it in the window's language (sourceNames);
 // a notice kept before it said its names, or from an agent that gives none, keeps the name it came with.
 const sourceName=row=>row.source==='terminal'?t('Retis Terminal'):row.sourceNames?.[currentLocale()]||row.sourceName||t('Agent');
 const mount=()=>{
  list?.dispose();
  // A filter by source: all, unread, then each source a kept notice came from.
  const shows=[{id:'',label:t('All'),test:()=>true},{id:'unread',label:t('Unread'),test:row=>!row.read},
   ...sources.map(source=>({id:'source:'+source.id,label:source.id==='terminal'?t('Retis Terminal'):source.names?.[currentLocale()]||source.name||t('Agent'),test:row=>row.source===source.id}))];
  list=kit.mountListDetail(body,{name:'notices',label:t('Notifications'),locale:currentLocale(),kept,filter:t('Filter notifications'),minList:240,minDetail:300,
   columns:[{key:'title',label:t('Notification'),value:row=>said(row).title},
    {key:'received',label:t('Received'),align:'end',sort:'time',value:row=>row.received*1000,text:row=>when(row.received)},
    {key:'source',label:t('Source'),hidden:true,value:sourceName},
    {key:'unread',label:t('Unread first'),hidden:true,sort:'number',value:row=>row.read?1:0}],
   shows,start:{show:shows.some(item=>item.id===showing)?showing:''},onChange:value=>{showing=value.show;},
   sort:{key:'received',descending:true},key:row=>row.id,state:row=>row.read?'':'unread',
   search:row=>[row.title,row.body,...Object.values(row.translations||{}).flatMap(words=>[words.title,words.body]),sourceName(row),t(LEVELS[row.level]||'Information')].join(' '),
   waiting:t('Loading… {0} s'),empty:t('No notifications yet. Alerts from your agents and the Terminal’s own notices appear here.'),none:t('No notifications match.'),
   detail:(row,pane)=>drawNotice(row,pane)});
 };
 let rows=[];
 function apply(value,{detail=true}={}){
  last=value;rows=value.notices||[];setUnread(value.unread);
  summary.textContent=value.unread?t('{0} unread of {1}',value.unread,rows.length):rows.length?t('{0} notifications, all read',rows.length):'';
  keep.replaceChildren(...(value.keepChoices||[1,7,30,90]).map(days=>new Option(days===1?t('1 day'):t('{0} days',days),String(days))));
  keep.value=String(value.keepDays||30);
  const known=(value.sources||[]).map(source=>source.id).join('\n');
  if(!list||known!==sources.map(source=>source.id).join('\n')){sources=value.sources||[];mount();}
  list.update(rows,{detail});
 }
 async function load(withDetail=true){
  const stop=list?list.wait(t('Loading… {0} s')):()=>{};
  try{const value=await api('/api/notices');if(!closed)apply(value,{detail:withDetail});}
  catch(error){if(!closed)say(error.message);}
  finally{stop();}
 }
 state.reload=withDetail=>{if(!closed)load(withDetail);};
 // Another language draws the open centre again, its notices' own words included.
 function relabel(){if(list&&last){mount();apply(last);}}
 document.addEventListener('ui-language:changed',relabel);
 async function send(path,value,method='POST'){
  say('');const stop=list?.wait(t('Saving… {0} s'))||(()=>{});
  try{const answer=await api(path,{method,body:value});if(!closed)apply(answer);return true;}
  catch(error){if(!closed)say(error.message);return false;}
  finally{stop();}
 }

 /** One notice: what it says, where it came from and when, read or unread; Delete. Opening it marks it read. */
 function drawNotice(row,pane){
  pane.classList.add('notice-detail');
  const words=said(row);
  pane.append(el('h3',null,words.title));
  if(words.body)pane.append(el('p','notice-body',words.body));
  const fields=el('div','notice-fields');
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Notification'),fields:[{label:t('Source'),value:sourceName(row)},{label:t('Kind'),value:t(LEVELS[row.level]||'Information')},
    {label:t('State'),value:row.read?t('Read'):t('Unread')}]},
   {label:t('Times'),fields:[{label:t('Happened'),value:when(row.at)},{label:t('Received'),value:when(row.received)}]}],{locale:currentLocale()});
  pane.append(fields);
  const line=el('div','notice-actions');
  line.append(button(row.read?'Mark unread':'Mark read',()=>send('/api/notices/mark',{ids:[row.id],read:!row.read})),
   button('Delete',()=>send('/api/notices/delete',{ids:[row.id]}),'subtle danger'));
  pane.append(line);
  shown=row;
  // Only a notice the person opens is read: the list choosing its first row by itself (on opening, or after a filter
  // change) leaves it unread.
  const opened=picked;picked=false;
  if(!row.read&&opened)send('/api/notices/mark',{ids:[row.id],read:true}).catch(()=>{});
 }
 // `shown`: the notice the detail shows now, which the list may have opened by itself.
 let picked=false,shown=null;
 body.addEventListener('pointerdown',event=>{if(event.target.closest('.ld-row'))picked=true;},true);
 body.addEventListener('keydown',event=>{if(/^(Arrow(Up|Down)|Page(Up|Down)|Home|End)$/.test(event.key)&&event.target.closest('.ld-rows,.ld-row,[role="listbox"]'))picked=true;},true);
 // A click on the row already open chooses nothing new, so the list draws no detail (the kit's choose() returns at
 // once): that click is the person opening it, and reads it. Enter or Space on the list does the
 // same. Either way the press doesn't carry over to the list's next choice.
 body.addEventListener('click',event=>{if(picked&&shown&&!shown.read&&event.target.closest?.('.ld-row'))send('/api/notices/mark',{ids:[shown.id],read:true}).catch(()=>{});picked=false;});
 body.addEventListener('keydown',event=>{if((event.key==='Enter'||event.key===' ')&&shown&&!shown.read&&event.target.closest?.('.ld-rows'))send('/api/notices/mark',{ids:[shown.id],read:true}).catch(()=>{});picked=false;});

 $('[data-notices-all-read]').onclick=()=>send('/api/notices/mark',{all:true,read:true});
 $('[data-notices-clear]').onclick=()=>{
  if(dialog.querySelector('.notices-confirm'))return;
  const sure=el('div','notices-confirm');
  sure.append(el('span',null,t('Delete every notification kept here? The agents keep their own records.')),
   button('Delete all',()=>{sure.remove();send('/api/notices/delete',{all:true});},'subtle danger'),button('Cancel',()=>sure.remove()));
  $('.notices-tools').after(sure);
 };
 keep.onchange=()=>send('/api/notices/settings',{keepDays:Number(keep.value)},'PUT');
 mount();load();
 return dialog;
}

/** `deps`: api, signedIn() and show(text) (a short pop-up that is not itself kept again). */
export function installNotices(deps){
 api=deps.api;signedIn=deps.signedIn||(()=>false);show=deps.show||null;
 if(!document.querySelector('link[data-notices-style]')){const link=document.createElement('link');link.rel='stylesheet';link.href='./notices.css';link.dataset.noticesStyle='';document.head.append(link);}
 document.addEventListener('click',event=>{if(event.target.closest('[data-notices-open]'))openNotices();});
 clearInterval(timer);timer=setInterval(collectNotices,ASK_EVERY);
 setTimeout(collectNotices,3000);
}
export const noticesForTests={setUnread,get unread(){return unread;}};
