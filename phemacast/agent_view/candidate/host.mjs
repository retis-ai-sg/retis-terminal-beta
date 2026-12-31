/* Isolated adoption candidate. Generic mounting only; never imported by Terminal. */
import {previewLimits,checkedPreview} from '../confined/preview.mjs';
import {TIMED_OUT,CHANNEL_WORDS,namesSentence} from '../confined/channel_words.mjs';
import {CallSession,callDeclaration,callWord} from './call.mjs';
import {fileOffer,saveBlob,saveCard,saveWord,showFile} from './save_file.mjs';
const PROTOCOL='phemacast:agent-view-message/1';
const MAX=300000;
const INSTANCE_CALLS={'parameters':'parameters','set-parameters':'setParameters','save-snapshot':'saveSnapshot','snapshots':'snapshots','read-snapshot':'readSnapshot',
 'schedule':'schedule','runs':'runs','run-now':'runNow','stop-run':'stopRun','notify-destinations':'notifyDestinations','kept-read':'keptRead','kept-write':'keptWrite','kept-drop':'keptDrop',
 'panels':'panels','panel-parameters':'panelParameters','set-panel-parameters':'setPanelParameters'};
// Some embedded browsers never load an opaque-origin sandboxed frame; say so instead of leaving a blank view.
const START_FAILED='The view did not start. This browser may block sandboxed frames.';
const UNSAFE_TEXT=/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/;
const UNSAFE_ALL=new RegExp(UNSAFE_TEXT.source,'g');
/* AI actions (`AgentView#action`): the container asks the open view to take an action its reviewed manifest offers AI
 * apps (`phemacast:ai-actions`). The view's own code runs it in its frame, as a click would. */
const ACTION_WORDS={closed:'The view is not open; open its Browser window first.',undeclared:"This view doesn't take that action.",
 never:"AI apps can't take that action.",snapshot:'This view shows a snapshot; switch it to live content first.',
 live:'This view shows live content; switch it to a snapshot first.',busy:'This view is busy with another action; try again in a moment.',
 late:'The view did not answer in time; check with describe before repeating.',gone:'The view closed before it answered; check with describe before repeating.',
 input:'Give the action plain JSON input.',large:"The action's input or answer exceeds its limit.",failed:'The view could not take that action.',
 fenced:"An AI app's action can't do that in this view."};
/* A picture of the open view (`AgentView#preview`), for a container's last-known-good preview. The container keeps
 * these to itself (it keeps its last picture when a view declines), so they are not translated. */
const PREVIEW_WORDS={cannot:'This view cannot draw a preview.',busy:'This view is busy.',drawing:'A preview is already being drawn.',
 late:'This view did not draw a preview in time.',gone:'This view closed.',failed:'This view did not draw a preview.'};
/* Unsaved work (`AgentView#save`): the container asks a view that said it has unsaved work to save it, before it closes. */
const SAVE_WORDS={none:"This view has nothing to save.",cannot:'Open this view to save it.',late:'The view did not save in time.',
 gone:'The view closed before it saved.',failed:"The view couldn't save."};
// While an action runs, the view can't start, stop or drop work unless the action's declared effect is for that.
const FENCED=['schedule','run-now','stop-run','kept-drop'],UNFENCED=['schedule','delete'];
/** A link a view asks to open (`openLink`): an absolute http or https address of at most 2,048 characters, with no
 * user name or password in it. The container opens it in a new tab that has no way back to it and sends no referrer;
 * the browser itself lets that happen only right after the person's own click in the view. */
export function linkTarget(value){
 const text=typeof value?.url==='string'?value.url.trim():'';
 const refuse=()=>{throw Error('Send an http or https link.');};
 if(!text||text.length>2048||UNSAFE_TEXT.test(text))refuse();
 let url;try{url=new URL(text);}catch{refuse();}
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password)refuse();
 return url.href;
}
/** A page a view asks to open (`openPhema`): the key its container's catalogs list it under, `<catalog>:<name>`, where
 * <catalog> is up to 32 lower-case letters and <name> is what the page's link names: a lower-case letter or digit, then
 * up to 63 more lower-case letters, digits or hyphens. The container decides which catalogs it opens pages from and
 * opens the page as a link to it would. Anything else is refused with "Send a catalog page key." */
export const PAGE_KEY=/^[a-z]{1,32}:[a-z0-9][a-z0-9-]{0,63}$/;
export function pageKey(value){
 const key=typeof value?.key==='string'?value.key:'';
 if(!PAGE_KEY.test(key))throw Error('Send a catalog page key.');
 return key;
}
/** The places a view's own page is offered (`places()`; Alvin, 2026-12-13, coding consultant plan section 7): the same
 * program's page on this computer, on a paired computer or through Plaza, as its container lists them. Each is
 * {key, name, where, via, current}: the key the container keeps it under (`local:<id>`, `local:<computer>:<id>`), the
 * program's and the computer's names, how the container reaches it (`here`, `network`, `plaza`) and whether it is the
 * view's own. At most 50; anything else from the container is left out. `openPlace(key)` opens one in a new window,
 * from the person's own click, as the container opens a kept page. `invokeAt(key, request)` (T-CC2, Alvin, 2026-12-14)
 * sends one of the view's own references to the program at that place, as that place's page sends it (place-calls.mjs). */
export const PLACE_KEY=/^local:(?:[A-Za-z0-9_.-]{1,128}:)?[a-z0-9][a-z0-9-]{0,63}$/;
export function placeKey(value){
 const key=typeof value?.key==='string'?value.key:'';
 if(!PLACE_KEY.test(key))throw Error("Send one of this page's places.");
 return key;
}
const placeText=(value,most)=>typeof value==='string'?value.replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,most):'';
export function viewPlaces(value){
 const rows=Array.isArray(value)?value:[];
 return rows.filter(row=>row&&typeof row==='object'&&PLACE_KEY.test(row.key||'')&&['here','network','plaza'].includes(row.via))
  .slice(0,50).map(row=>({key:row.key,name:placeText(row.name,120),where:placeText(row.where,80),via:row.via,current:row.current===true}));
}
/** Points a view asks its container to hold (`holdPoints`) for one resource its own agent keeps, such as a bid: the
 * agent's id, the resource (an id of up to 200 letters, digits or ._:/@+-), a whole number of points from 1 to
 * 1,000,000 and an ISO time when the hold ends, at most 15 days ahead. The container asks the person first; its server
 * holds the points on its Plaza for the mounted view's own agent, and refuses any other agent.
 * A hold may also name a payee (`payeeAgentId`, with `payeeName` for the person): another agent, whose owner the view's
 * agent pays from the hold when it settles it, such as a forum session asked a question at its price (plan
 * consultants-are-personas.md, section 6). The container's question names the payee; only the view's agent settles. */
const HOLD_RESOURCE=/^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}$/,HOLD_DAYS=15,HOLD_AGENT=/^[A-Za-z0-9][A-Za-z0-9._:@+-]{0,199}$/;
export function pointHold(value,now=Date.now()){
 const refuse=()=>{throw Error('Send the agent, the resource, whole points and an end time within 15 days.');};
 if(!value||typeof value!=='object'||Array.isArray(value))refuse();
 const {agentId,resource,points,until,payeeAgentId,payeeName}=value;
 if(typeof agentId!=='string'||!agentId||agentId.length>200||typeof resource!=='string'||!HOLD_RESOURCE.test(resource)
  ||!Number.isInteger(points)||points<1||points>1000000||typeof until!=='string'||until.length>40)refuse();
 const end=Date.parse(until);
 if(!Number.isFinite(end)||end<=now||end>now+HOLD_DAYS*86400000)refuse();
 if(payeeAgentId===undefined||payeeAgentId===null)return {agentId,resource,points,until};
 const name=typeof payeeName==='string'?payeeName.replace(UNSAFE_ALL,'').trim().slice(0,120):'';
 if(typeof payeeAgentId!=='string'||!HOLD_AGENT.test(payeeAgentId)||payeeAgentId===agentId||!name)
  throw Error('Name the agent paid from the hold, other than the view\'s own, and its name.');
 return {agentId,resource,points,until,payeeAgentId,payeeName:name};
}
/** An agent a view asks its container to name on one of its own agent's resources' lists in Plaza (`allowAgent`), or to
 * take off them: the resource (an id, as for a hold) and its name, the agent by its Plaza id (a child agent as its
 * parent's id, "/" and its key) and its name, and whether it is allowed. Such an agent may see and open the resource,
 * never change it (AGENTS.md, 2026-12-21: adding a Persona to a forum). The container asks the person first; its server
 * changes the lists as the person, for the mounted view's own agent only. */
const LIST_AGENT=/^[A-Za-z0-9][A-Za-z0-9._:@+\/-]{0,299}$/;
export function agentAccess(value){
 const refuse=()=>{throw Error('Send the resource and its name, the agent and its name, and whether it is allowed.');};
 if(!value||typeof value!=='object'||Array.isArray(value))refuse();
 const {resource,resourceName,agentId,agentName,allow}=value;
 const clean=text=>typeof text==='string'?text.replace(UNSAFE_ALL,'').trim().slice(0,120):'';
 if(typeof resource!=='string'||!HOLD_RESOURCE.test(resource)||typeof agentId!=='string'||!LIST_AGENT.test(agentId)
  ||!clean(agentName)||typeof allow!=='boolean')refuse();
 return {resource,resourceName:clean(resourceName),agentId,agentName:clean(agentName),allow};
}
// The container's own words for naming an agent on a resource's lists, in the person's language.
const ACCESS_WORDS={
 en:{allow:'Let {agent} see and open {resource}? Plaza adds it to the lists of {resource}.',remove:'Take {agent} off the lists of {resource} in Plaza?',hold:'Allow',take:'Remove',cancel:'Cancel',declined:'Not changed.'},
 'zh-Hant':{allow:'要讓「{agent}」查看並開啟「{resource}」嗎？Plaza 會把它加入「{resource}」的名單。',remove:'要把「{agent}」從 Plaza 上「{resource}」的名單中移除嗎？',hold:'允許',take:'移除',cancel:'取消',declined:'未變更。'},
 'zh-Hans':{allow:'要让“{agent}”查看并打开“{resource}”吗？Plaza 会把它加入“{resource}”的名单。',remove:'要把“{agent}”从 Plaza 上“{resource}”的名单中移除吗？',hold:'允许',take:'移除',cancel:'取消',declined:'未变更。'},
 ja:{allow:'「{agent}」に「{resource}」の閲覧と使用を許可しますか？Plaza が「{resource}」のリストに追加します。',remove:'Plaza の「{resource}」のリストから「{agent}」を外しますか？',hold:'許可',take:'外す',cancel:'キャンセル',declined:'変更していません。'},
 es:{allow:'¿Permitir que {agent} vea y abra {resource}? Plaza lo añade a las listas de {resource}.',remove:'¿Quitar a {agent} de las listas de {resource} en Plaza?',hold:'Permitir',take:'Quitar',cancel:'Cancelar',declined:'Sin cambios.'},
 fr:{allow:'Autoriser {agent} à voir et ouvrir {resource} ? Plaza l’ajoute aux listes de {resource}.',remove:'Retirer {agent} des listes de {resource} dans Plaza ?',hold:'Autoriser',take:'Retirer',cancel:'Annuler',declined:'Aucun changement.'}};
export function accessWords(locale){
 const code=String(locale||'en');
 return ACCESS_WORDS[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||ACCESS_WORDS.en;
}
/** The question the container asks before it names an agent on a resource's lists, or takes it off. */
export function accessQuestion(access,{locale='en',title}={}){
 const resource=access.resourceName||String(title||'').replace(UNSAFE_ALL,'').trim().slice(0,200)||access.resource,words=accessWords(locale);
 return (access.allow?words.allow:words.remove).replace('{agent}',()=>access.agentName).replaceAll('{resource}',()=>resource);
}
// The container's own words for a hold, in the person's language.
const HOLD_WORDS={
 en:{ask:'Hold {points} points for {view} until {until}? They come back to you by then unless the agent uses them.',
  pay:'Hold {points} points for {payee}, asked in {view}, until {until}? Its owner gets them if it answers; otherwise they come back to you by then.',hold:'Hold points',cancel:'Cancel',declined:'Points not held.'},
 'zh-Hant':{ask:'要為「{view}」保留 {points} 點，直到 {until} 嗎？若未被使用，點數會在那之前退回給你。',
  pay:'要為「{payee}」保留 {points} 點（在「{view}」中提問），直到 {until} 嗎？若它回答，點數歸其擁有者；否則會在那之前退回給你。',hold:'保留點數',cancel:'取消',declined:'未保留點數。'},
 'zh-Hans':{ask:'要为“{view}”保留 {points} 点，直到 {until} 吗？若未被使用，点数会在那之前退回给你。',
  pay:'要为“{payee}”保留 {points} 点（在“{view}”中提问），直到 {until} 吗？若它回答，点数归其拥有者；否则会在那之前退回给你。',hold:'保留点数',cancel:'取消',declined:'未保留点数。'},
 ja:{ask:'「{view}」のために {points} ポイントを {until} まで確保しますか？使われなかったポイントはそれまでに戻ります。',
  pay:'「{payee}」のために {points} ポイントを {until} まで確保しますか（「{view}」での質問）？回答すればその所有者に支払われ、回答がなければそれまでに戻ります。',hold:'ポイントを確保',cancel:'キャンセル',declined:'ポイントは確保されませんでした。'},
 es:{ask:'¿Reservar {points} puntos para {view} hasta el {until}? Si el agente no los usa, vuelven a ti antes de esa hora.',
  pay:'¿Reservar {points} puntos para {payee}, preguntado en {view}, hasta el {until}? Su propietario los recibe si responde; si no, vuelven a ti antes de esa hora.',hold:'Reservar puntos',cancel:'Cancelar',declined:'No se reservaron puntos.'},
 fr:{ask:'Réserver {points} points pour {view} jusqu’au {until} ? Si l’agent ne les utilise pas, ils vous reviennent d’ici là.',
  pay:'Réserver {points} points pour {payee}, sollicité dans {view}, jusqu’au {until} ? Son propriétaire les reçoit s’il répond ; sinon, ils vous reviennent d’ici là.',hold:'Réserver les points',cancel:'Annuler',declined:'Aucun point réservé.'}};
export function holdWords(locale){
 const code=String(locale||'en');
 return HOLD_WORDS[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||HOLD_WORDS.en;
}
/** The question the container asks before it holds points, with the points and the end time in the person's format. */
export function holdQuestion(hold,{locale='en',timezone,title}={}){
 const until=new Intl.DateTimeFormat(locale,{dateStyle:'medium',timeStyle:'short',...(timezone?{timeZone:timezone}:{})}).format(new Date(hold.until));
 const view=String(title||'').replace(UNSAFE_ALL,'').trim().slice(0,200)||hold.agentId,words=holdWords(locale);
 return (hold.payeeAgentId?words.pay:words.ask).replace('{points}',new Intl.NumberFormat(locale).format(hold.points))
  .replace('{payee}',()=>hold.payeeName||'').replace('{view}',()=>view).replace('{until}',()=>until);
}
/** How long the container's dialog waits for the person before it answers Cancel by itself: less than the view waits
 * for its answer (confined/frame.mjs PERSON_WAIT_MS, 5 minutes), so a late click never acts after the view stopped
 * waiting. */
export const DIALOG_MS=290000;
/** The container's dialog for a hold (marked data-point-hold-request), drawn in the colors the container gives its
 * views (host-surface, host-text, host-accent): true only on the person's Hold; Cancel has focus; Cancel by itself
 * after `waitMs`. */
export function holdDialog(question,words,colors={},{waitMs=DIALOG_MS}={}){return new Promise(resolve=>{
 const color=(name,fallback)=>/^#[0-9a-f]{3,8}$/i.test(colors?.[name]||'')?colors[name]:fallback;
 const surface=color('host-surface','Canvas'),text=color('host-text','CanvasText'),accent=color('host-accent','AccentColor');
 const dialog=document.createElement('dialog');dialog.setAttribute('data-point-hold-request','');
 Object.assign(dialog.style,{maxWidth:'420px',padding:'14px 16px',border:'1px solid '+text,borderRadius:'8px',background:surface,color:text,font:'13px/1.5 system-ui,sans-serif'});
 const message=document.createElement('p');message.textContent=question;Object.assign(message.style,{margin:'0 0 12px'});
 const row=document.createElement('div');Object.assign(row.style,{display:'flex',justifyContent:'flex-end',gap:'8px'});
 const yes=document.createElement('button'),no=document.createElement('button');yes.type='button';no.type='button';
 yes.textContent=words.hold;no.textContent=words.cancel;
 const button={font:'inherit',padding:'4px 12px',borderRadius:'4px',cursor:'pointer',border:'1px solid '+accent};
 Object.assign(yes.style,button,{background:accent,color:surface});Object.assign(no.style,button,{background:'transparent',color:text,borderColor:text});
 let settled=false,timer=null;
 const done=value=>{if(settled)return;settled=true;clearTimeout(timer);dialog.close();dialog.remove();resolve(value);};
 yes.onclick=()=>done(true);no.onclick=()=>done(false);dialog.oncancel=event=>{event.preventDefault();done(false);};
 timer=setTimeout(()=>done(false),waitMs);
 row.append(no,yes);dialog.append(message,row);document.body.append(dialog);dialog.showModal();no.focus();
});}
/** What a view may say about itself in its container: its title, and a short status (work under way or a
 * warning) the container shows in the panel heading while it is set; `status: null` clears it. Plain text only. */
export function viewPresentation(value){
 if(!value||Array.isArray(value)||typeof value!=='object')throw Error('Provide a view title or status');
 const keys=Object.keys(value);
 if(!keys.length||keys.some(key=>key!=='title'&&key!=='status'))throw Error('Provide a view title or status');
 const out={};
 if('title' in value){
  if(typeof value.title!=='string')throw Error('Use a bounded plain text view title');
  const title=value.title.trim();
  if(!title||title.length>200||UNSAFE_TEXT.test(title))throw Error('Use a bounded plain text view title');
  out.title=title;
 }
 if('status' in value){
  const status=value.status;
  if(status===null)out.status=null;
  else{
   if(!status||typeof status!=='object'||Array.isArray(status)||Object.keys(status).some(key=>key!=='text'&&key!=='tone')||typeof status.text!=='string')
    throw Error('A view status is plain text with an info or warning tone');
   const text=status.text.trim(),tone=status.tone===undefined?'info':status.tone;
   if(!text||text.length>240||UNSAFE_TEXT.test(text)||(tone!=='info'&&tone!=='warning'))throw Error('Use a bounded plain text view status');
   out.status={text,tone};
  }
 }
 return out;
}
/** What a view says about its unsaved work (`phemacastAgentView.unsaved.set`): null when it has none, else a short
 * plain-text label of what is unsaved (at most 120 characters) and whether the view gave a save step (`onSave`). The
 * container shows the label, as it came, when the person closes or quits. */
export function unsavedState(value){
 if(value===null||value===undefined)return null;
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>key!=='what'&&key!=='canSave'))throw Error('Say what is unsaved in a few words');
 const what=typeof value.what==='string'?value.what.replace(/\s+/g,' ').trim():'';
 if(!what||what.length>120||UNSAFE_TEXT.test(what)||typeof value.canSave!=='boolean')throw Error('Say what is unsaved in a few words');
 return {what,canSave:value.canSave};
}
/** What a view says closing it removes (`phemacastAgentView.keeps.set`): null when it keeps nothing a close would
 * take, else a short plain-text label of what goes, in the view's own words (at most 120 characters). Saved content
 * the view keeps in its window (its Phema's parameters) goes with the window; the container asks before it closes. */
export function keepsState(value){
 if(value===null||value===undefined)return null;
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>key!=='what'))throw Error('Say what closing removes in a few words');
 const what=typeof value.what==='string'?value.what.replace(/\s+/g,' ').trim():'';
 if(!what||what.length>120||UNSAFE_TEXT.test(what))throw Error('Say what closing removes in a few words');
 return {what};
}
/** A view's answer to Save: {saved: true}, or {saved: false, reason} with a short plain-text reason. */
export function saveAnswer(value){
 if(value?.saved===true)return {saved:true};
 const reason=typeof value?.reason==='string'?value.reason.replace(UNSAFE_ALL,' ').trim().slice(0,200):'';
 return {saved:false,reason:reason||SAVE_WORDS.failed};
}
const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const utf64=text=>btoa(String.fromCharCode(...new TextEncoder().encode(text)));
function encoded(text){const data=new TextEncoder().encode(text);let raw='';for(let n=0;n<data.length;n+=8192)raw+=String.fromCharCode(...data.subarray(n,n+8192));return btoa(raw);}
const decode="s=>new TextDecoder().decode(Uint8Array.from(atob(s),c=>c.charCodeAt(0)))";
/** The Plazas a container may give a program on its own computer (Retis MAS Manager's Plaza links): at most 20, each
 an http(s) origin and two flags, never a sign-in or identity. */
function plazaList(value){
 if(!Array.isArray(value)||value.length>20||value.some(row=>!row||typeof row!=='object'||Array.isArray(row)||Object.keys(row).some(key=>!['url','current','authorized'].includes(key))
  ||typeof row.url!=='string'||row.url.length>200||!/^https?:\/\/[^/?#@\s]+$/i.test(row.url)||typeof row.current!=='boolean'||typeof row.authorized!=='boolean'))throw Error('Invalid Plaza list');
 return value.map(({url,current,authorized})=>({url,current,authorized}));
}
function sourceList(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).length>32||Object.entries(value).some(([schema,row])=>!/^[A-Za-z0-9_.:-]{1,120}$/.test(schema)
  ||!row||typeof row!=='object'||Array.isArray(row)||Object.keys(row).some(key=>!['agentId','name','from'].includes(key))||typeof row.agentId!=='string'||!/^[A-Za-z0-9_.:-]{1,200}$/.test(row.agentId)
  ||typeof row.name!=='string'||row.name.length>120||!['block','phema'].includes(row.from)))throw Error('Invalid data sources');
 return Object.fromEntries(Object.entries(value).map(([schema,{agentId,name,from}])=>[schema,{agentId,name,from}]));
}
export function presentationContext(value={}){
 const keys=['locale','timezone','theme','density','colors','format','plazas','dataSources','showSource','account'];
 if(!value||typeof value!=='object'||Object.keys(value).some(key=>!keys.includes(key)))throw Error('View context may contain presentation fields only');
 const context={locale:'en',timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,theme:'light',density:'compact',colors:{},format:{},...value};
 if(typeof context.locale!=='string'||context.locale.length>35||typeof context.timezone!=='string'||context.timezone.length>80||typeof context.theme!=='string'||!/^[-a-z0-9]{1,40}$/i.test(context.theme)||!['compact','comfortable'].includes(context.density))throw Error('Invalid presentation context');
 new Intl.DateTimeFormat(context.locale,{timeZone:context.timezone});
 if(!context.colors||Array.isArray(context.colors)||typeof context.colors!=='object'||Object.keys(context.colors).length>64||Object.entries(context.colors).some(([name,color])=>!/^[-a-z]{1,40}$/.test(name)||!/^#(?:[a-f0-9]{3}|[a-f0-9]{4}|[a-f0-9]{6}|[a-f0-9]{8})$/i.test(color)))throw Error('Use bounded color tokens');
 // The viewer's display format (phemacast/web/value-format.js): a few short settings, never data.
 if(!context.format||Array.isArray(context.format)||typeof context.format!=='object'||Object.keys(context.format).length>8||Object.entries(context.format).some(([name,setting])=>!/^[A-Za-z]{1,20}$/.test(name)||!['string','number','boolean'].includes(typeof setting)||String(setting).length>20))throw Error('Invalid display format');
 if(context.plazas!==undefined)context.plazas=plazaList(context.plazas);
 // One source per schema: the source the viewer chose for each schema the page declares, and whether sources show.
 if(context.dataSources!==undefined)context.dataSources=sourceList(context.dataSources);
 if(context.showSource!==undefined&&typeof context.showSource!=='boolean')throw Error('Invalid source display');
 // The window's account as the container names it, its display name only (release 0.3.1, N7: Alvin, 2026-12-27, every
 // view may learn it), so a view can say when it serves another account. Never an id or an e-mail address.
 if(context.account!==undefined&&(typeof context.account!=='string'||!context.account||context.account.length>80))throw Error('Invalid account name');
 return structuredClone(context);
}
export async function sha256(value){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))).map(b=>b.toString(16).padStart(2,'0')).join('');}
const sdk=`(()=>{
 const decode=${decode};let port=null,sequence=0,context=null,unsaved=null,saver=null,keeps=null;const pending=new Map(),actions=new Map(),parameterHandlers=new Set();
 // A call with no answer in time says so in the viewer's language (confined/channel_words.mjs). LATE holds no words
 // when the view's own script names the English sentence, so a view keyed on that English gets it as written.
 const LATE=__LATE_WORDS__,late=()=>{const code=String(context&&context.locale||'en');
  return LATE[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||'${TIMED_OUT}';};
 // Unsaved work: the view says what, and gives its own save step; the container asks before it closes.
 const tellUnsaved=()=>{if(port)send('unsaved',unsaved?{what:unsaved,canSave:!!saver}:null).catch(()=>{});};
 // What closing removes: content the view keeps in its window, which goes with it; the container asks before it closes.
 const tellKeeps=()=>{if(port)send('keeps',keeps?{what:keeps}:null).catch(()=>{});};
 async function save(data){
  if(typeof data.id!=='string'||!/^save-[0-9]+$/.test(data.id))return;let reply;
  try{if(!saver)throw Error("${SAVE_WORDS.cannot}");const result=await saver();
   reply={ok:true,value:result&&typeof result==='object'&&result.saved===false?{saved:false,reason:String(result.reason||'')}:{saved:true}};
   if(reply.value.saved){unsaved=null;}}
  catch(error){reply={ok:true,value:{saved:false,reason:String(error&&error.message||error||'')}};}
  port.postMessage({schema:'${PROTOCOL}',type:'save-reply',id:data.id,...reply});
 }
 function apply(value){context={...context,...value};document.documentElement.lang=context.locale;
  document.documentElement.dataset.theme=context.theme;for(const [name,value] of Object.entries(context.colors||{}))if(/^[a-z-]+$/.test(name)&&/^#[a-f0-9]{3,8}$/i.test(value))document.documentElement.style.setProperty('--'+name,value);}
 // An action the container asks for (actions.handle): the view's own function runs it and its answer goes back.
 async function answer(data){
  if(typeof data.id!=='string'||!/^action-[0-9]+$/.test(data.id))return;let reply;
  try{
   const value=data.value&&typeof data.value==='object'?data.value:{},fn=typeof value.action==='string'?actions.get(value.action):null;
   if(!fn)throw Error("${ACTION_WORDS.undeclared}");
   const result=await fn(value.input,{by:typeof value.by==='string'?value.by:''}),text=JSON.stringify(result===undefined?null:result)??'null';
   if(text.length>${MAX})throw Error("${ACTION_WORDS.large}");
   reply={ok:true,value:JSON.parse(text)};
  }catch(error){reply={ok:false,error:String(error&&error.message||error||'${ACTION_WORDS.failed}')};}
  port.postMessage({schema:'${PROTOCOL}',type:'action-reply',id:data.id,...reply});
 }
 function send(type,value){if(!port)throw Error('View channel is not ready');const id='request-'+(++sequence);return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error(late()));},35000);pending.set(id,{resolve,reject,timer});port.postMessage({schema:'${PROTOCOL}',type,id,value});});}
 Object.defineProperty(globalThis,'phemacastAgentView',{value:Object.freeze({
  requestKey:()=>Array.from(crypto.getRandomValues(new Uint8Array(16))).map(x=>x.toString(16).padStart(2,'0')).join(''),
  invoke:value=>send('invoke',value),setMode:value=>send('set-mode',value),
  status:value=>send('status',value),setPresentation:value=>send('presentation',value),
  parameters:()=>send('parameters',{}),setParameters:value=>send('set-parameters',value),
  panels:()=>send('panels',{}),panelParameters:panel=>send('panel-parameters',{panel}),setPanelParameters:(panel,values)=>send('set-panel-parameters',{panel,values}),
  saveSnapshot:value=>send('save-snapshot',value),snapshots:()=>send('snapshots',{}),readSnapshot:id=>send('read-snapshot',{id}),
  schedule:value=>send('schedule',value),runs:()=>send('runs',{}),runNow:value=>send('run-now',value),stopRun:value=>send('stop-run',value),
  notify:Object.freeze({destinations:()=>send('notify-destinations',{})}),
  kept:Object.freeze({read:key=>send('kept-read',{key}),write:(key,value)=>send('kept-write',{key,value}),drop:key=>send('kept-drop',{key})}),
  // The page's values as they change ({values}, as parameters() answers them); also the document's phemacast:parameters.
  onParameters:fn=>{if(typeof fn!=='function')throw Error('Give onParameters a function');parameterHandlers.add(fn);return ()=>{parameterHandlers.delete(fn);};},
  actions:Object.freeze({handle:(name,fn)=>{if(typeof name!=='string'||!/^[a-z][a-z0-9_]{0,63}$/.test(name)||typeof fn!=='function')throw Error('Name the action and give it a function');actions.set(name,fn);}}),
  unsaved:Object.freeze({set:value=>{const what=value&&typeof value==='object'?String(value.what??'').replace(/\\s+/g,' ').trim().slice(0,120):'';unsaved=value&&what?what:null;tellUnsaved();},
   onSave:fn=>{if(fn!==null&&typeof fn!=='function')throw Error('Give onSave a function');saver=fn;if(unsaved)tellUnsaved();}}),
  keeps:Object.freeze({set:value=>{const what=value&&typeof value==='object'?String(value.what??'').replace(/\\s+/g,' ').trim().slice(0,120):'';keeps=value&&what?what:null;tellKeeps();}}),
  get context(){return context;}}),writable:false});
 addEventListener('message',function connect(event){if(event.source!==parent||event.data?.schema!=='${PROTOCOL}'||event.data.type!=='connect'||event.ports.length!==1||port)return;
  port=event.ports[0];apply(event.data.context);
  port.onmessage=message=>{const data=message.data;if(data?.schema!=='${PROTOCOL}')return;if(data.type==='event'){dispatchEvent(new CustomEvent('phemacast:event',{detail:data.value}));return;}
   if(data.type==='context'){apply(data.context);document.dispatchEvent(new CustomEvent('phemacast:context',{detail:context}));return;}
   if(data.type==='parameters'){for(const fn of [...parameterHandlers])try{fn(data.value);}catch{}document.dispatchEvent(new CustomEvent('phemacast:parameters',{detail:data.value}));return;}
   if(data.type==='action'){answer(data);return;}if(data.type==='save'){save(data);return;}const wait=pending.get(data.id);if(!wait)return;pending.delete(data.id);clearTimeout(wait.timer);data.ok?wait.resolve(data.value):wait.reject(Error(data.error||'Operation failed'));};port.start();
  if(unsaved)tellUnsaved();if(keeps)tellKeeps();dispatchEvent(new CustomEvent('phemacast:ready',{detail:context}));
  (0,eval)(decode('__OWNER_SCRIPT__'));
 });
 parent.postMessage({schema:'${PROTOCOL}',type:'ready'},'*');
})();`;
function renderReview(value,root){
 if(value==null||typeof value!=='object'){const text=String(value??'—');root.textContent=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(text)?'Selected item':/^[a-f0-9]{64}$/i.test(text)?'Pinned revision':text.length>500?'Bounded content ('+text.length+' characters)':text;return;}
 const list=document.createElement('dl');for(const [name,item] of Object.entries(value).slice(0,80)){
  const key=document.createElement('dt');key.textContent=name;const detail=document.createElement('dd');renderReview(item,detail);list.append(key,detail);
 }root.append(list);
}
export class AgentView {
 constructor(root,{transport,context,confirm,confirmHold=holdDialog,compositionChannel=null,onMode=()=>{},onStatus=()=>{},onPresentation=()=>{},onSettled=()=>{},onUnsaved=()=>{},onKeeps=()=>{},openPhema=null,places=null,openPlace=null,invokeAt=null,call=null,saveFile=null,viewTitle=null,startTimeoutMs=20000,previewTimeoutMs=10000}){this.places=places;this.openPlace=openPlace;this.invokeAt=invokeAt;this.onUnsaved=onUnsaved;this.onKeeps=onKeeps;this.keeps=null;
  // A file a view offers (save_file.mjs): `saveFile` may ask in the container's own way; by default, the container's card.
  // `viewTitle()` names the view as its container shows it (the window's title, in the viewer's language); the save
  // card names the view by it, else by the view's own title.
  this.saveFile=saveFile;this.viewTitle=viewTitle;this.offering=false;
  // Calls (call.mjs): `call` is {client, consent?, allowKeep?}; a container without it answers that it can't make calls.
  this.callAdapter=call;this.callSession=null;this.unsaved=null;this.saves=new Map();this.saveSequence=0;this.root=root;this.openPhema=openPhema;this.confirmHold=confirmHold;this.transport=transport;this.compositionChannel=compositionChannel;this.context=presentationContext(context);this.confirm=confirm;this.onMode=onMode;this.onStatus=onStatus;this.onPresentation=onPresentation;this.onSettled=onSettled;this.startTimeoutMs=startTimeoutMs;this.previewTimeoutMs=previewTimeoutMs;this.epoch=0;this.frame=null;this.port=null;this.pending=new Set();
  this.spec=null;this.sourceMode=null;this.running=null;this.actionSequence=0;this.previews=new Map();this.previewSequence=0;}
 async mount(spec){
  const epoch=++this.epoch;
  for(const [key,asset] of Object.entries(spec.assets)){if(await sha256(asset.text)!==asset.digest)throw Error('Owner asset integrity mismatch');}
  if(epoch!==this.epoch){this.transport('close',{},spec.mountId).catch(()=>{});return;}
  // spec was verified server-side against an approved immutable manifest. No URL
  // or operation target from the frame is ever passed directly to fetch.
  const nonce=crypto.randomUUID().replaceAll('-','');
  let runtimeText=null;
  if(spec.runtime){
   if(spec.runtime.type!=='quickjs-wasm'||!/^[a-f0-9]{64}$/.test(spec.runtime.digest)||spec.runtime.path!=='/api/agent-view-runtime/'+spec.runtime.digest+'/frame.js')throw Error('Unsupported confined runtime');
   const response=await fetch(spec.runtime.path,{credentials:'omit',redirect:'error'});if(!response.ok)throw Error('Confined runtime unavailable');runtimeText=await response.text();
   if(await sha256(runtimeText)!==spec.runtime.digest)throw Error('Confined runtime integrity mismatch');
  }
  if(this.compositionChannel&&!runtimeText)throw Error('Composition channels require the verified confined runtime.');
  const late=JSON.stringify(namesSentence(spec.assets.script.text,TIMED_OUT)?{}:CHANNEL_WORDS[TIMED_OUT]);
  const bootstrap=runtimeText||sdk.replace('__LATE_WORDS__',()=>late).replace('__OWNER_SCRIPT__',encoded(spec.assets.script.text));
  const csp="default-src 'none'; script-src 'nonce-"+nonce+"' "+(runtimeText?"'wasm-unsafe-eval'":"'unsafe-eval'")+"; style-src "+(runtimeText?"'unsafe-inline'":"'nonce-"+nonce+"'")+"; connect-src 'none'; img-src 'none'; media-src 'none'; font-src 'none'; frame-src 'none'; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
  const frame=document.createElement('iframe');frame.title=spec.title||'Agent view';frame.setAttribute('sandbox','allow-scripts allow-forms');frame.setAttribute('referrerpolicy','no-referrer');frame.setAttribute('credentialless','');frame.style.cssText='display:block;border:0;width:100%;height:100%;min-height:0;background:transparent';
  if(runtimeText)frame.src=spec.runtime.path.replace(/\/frame\.js$/,'/frame');
  else frame.srcdoc='<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+escape(csp)+'">'+(runtimeText?'<main></main>':'<style nonce="'+nonce+'">'+(spec.assets.style?.text||'').replace(/<\/style/gi,'<\\/style')+'</style>'+spec.html)+'<script nonce="'+nonce+'">'+bootstrap.replace(/<\/script/gi,'<\\/script')+'<\/script>';
  const previous=this.frame,previousMount=this.mountId;this.cleanup?.();this.endCall('closed');this.finishAction(null,Error(ACTION_WORDS.gone));this.endPreviews();this.endSaves();this.setUnsaved(null);this.setKeeps(null);
  // The verified mount spec, kept for its declared AI actions (spec.aiActions) and source mode.
  this.spec=spec;this.sourceMode=spec.sourceMode;this.mountId=spec.mountId;this.port?.close();this.port=null;this.frame=frame;
  if(previousMount)this.transport('close',{},previousMount).catch(()=>this.onStatus('Previous view close pending'));
  const connect=event=>{
   if(this.frame!==frame||epoch!==this.epoch||event.source!==frame.contentWindow||event.origin!=='null'||event.data?.schema!==PROTOCOL||event.data.type!=='ready')return;
   removeEventListener('message',connect);const channel=new MessageChannel();this.port=channel.port1;const pending=this.pending=new Set();
   this.port.onmessage=async event=>{
    const data=event.data;
    // An action's answer carries the action's own id (action-N), so it is read before the frame's requests (request-N).
    if(data?.schema===PROTOCOL&&data.type==='action-reply'){if(this.frame===frame&&epoch===this.epoch)this.actionReply(data,frame);return;}
    // So does a picture's (preview-N).
    if(data?.schema===PROTOCOL&&data.type==='preview-reply'){if(this.frame===frame&&epoch===this.epoch)this.previewReply(data,frame);return;}
    // And a save's (save-N).
    if(data?.schema===PROTOCOL&&data.type==='save-reply'){if(this.frame===frame&&epoch===this.epoch)this.saveReply(data,frame);return;}
    // Where the view marked its call tiles, as the confined frame measured it; it answers nothing.
    if(data?.schema===PROTOCOL&&data.type==='call-surface'){if(this.frame===frame&&epoch===this.epoch&&spec.runtime)this.callSession?.place(data.value);return;}
    if(this.frame!==frame||epoch!==this.epoch||data?.schema!==PROTOCOL||!/^request-\d+$/.test(data.id||'')||!['invoke','set-mode','status','presentation','open-link','open-phema','hold-points','allow-agent','places','open-place','invoke-at','unsaved','keeps','call-join','call-set','call-leave','call-video','call-listen','call-say','call-caption','call-effects','call-camera','call-devices','save-file',...Object.keys(INSTANCE_CALLS)].includes(data.type)||JSON.stringify(data).length>MAX)return;
    if(pending.size>=16||pending.has(data.id))return;
    pending.add(data.id);let response;
    try{
     if(FENCED.includes(data.type)&&this.running&&!UNFENCED.includes(this.running.effect))throw Error(ACTION_WORDS.fenced);
     let value=data.value;
     if(data.type==='presentation'){
      const presentation=viewPresentation(value);if(presentation.title)frame.title=presentation.title;this.onPresentation(presentation);
      response={schema:PROTOCOL,id:data.id,ok:true,value:presentation};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='unsaved'){
      // What the view says is unsaved; the container asks the person about it before it closes the view.
      const state=unsavedState(value);this.setUnsaved(state);
      response={schema:PROTOCOL,id:data.id,ok:true,value:{unsaved:!!state}};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='keeps'){
      // What closing removes; the container asks the person before it closes the view.
      const state=keepsState(value);this.setKeeps(state);
      response={schema:PROTOCOL,id:data.id,ok:true,value:{keeps:!!state}};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='open-link'){
      // The frame is sandboxed with scripts only, so the container opens the page: a new tab, no opener, no referrer.
      globalThis.open(linkTarget(value),'_blank','noopener,noreferrer');
      response={schema:PROTOCOL,id:data.id,ok:true,value:{opened:true}};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='open-phema'){
      // A page of the container's catalogs, opened by the container (`openPhema(key)`, which answers whether it opened
      // one). Only the confined runtime checks the person's click before it asks, so a plain frame can't.
      if(!spec.runtime)throw Error('Only a confined view may open a page.');
      const key=pageKey(value);
      if(typeof this.openPhema!=='function'||!await this.openPhema(key))throw Error("This page isn't available here.");
      response={schema:PROTOCOL,id:data.id,ok:true,value:{opened:true}};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='hold-points'){
      // Points the person holds for one resource the view's own agent keeps (a bid). Only a confined view asks, never
      // while an AI app's action runs, and only after the person's yes in the container's own dialog. The server holds
      // them on its Plaza for this mount's agent and refuses any other.
      if(!spec.runtime)throw Error('Only a confined view may hold points.');
      if(this.running)throw Error(ACTION_WORDS.fenced);
      const hold=pointHold(value),words=holdWords(this.context.locale);
      if(!await this.confirmHold(holdQuestion(hold,{...this.context,title:frame.title||spec.title}),words,this.context.colors))throw Error(words.declined);
      // The payee's name is only for the question: the server passes on the payee's id, and Plaza checks it.
      const {payeeName,...sent}=hold;
      const result=await this.transport('hold-points',{requestId:'view:'+crypto.randomUUID(),...sent},spec.mountId);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='allow-agent'){
      // An agent named on one of the view's own agent's resources' lists in Plaza, or taken off them (adding a Persona
      // to a forum): only a confined view asks, never while an AI app's action runs, and only after the person's yes in
      // the container's own dialog. The server changes the lists as the person, for this mount's agent only.
      if(!spec.runtime)throw Error('Only a confined view may change who may open its resources.');
      if(this.running)throw Error(ACTION_WORDS.fenced);
      const access=agentAccess(value),words=accessWords(this.context.locale);
      // The yes button says what it does: Allow, or Remove when the agent is taken off.
      if(!await this.confirmHold(accessQuestion(access,{...this.context,title:frame.title||spec.title}),access.allow?words:{...words,hold:words.take},this.context.colors))throw Error(words.declined);
      const result=await this.transport('allow-agent',{resource:access.resource,member:access.agentId,allow:access.allow},spec.mountId);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='places'||data.type==='open-place'){
      // The same page elsewhere (`places()`), and opening one of them (`openPlace(key)`, from the person's click,
      // which only the confined runtime checks): the container lists and opens them, and each program decides who may
      // do what there.
      if(!spec.runtime)throw Error('Only a confined view may ask for its places.');
      if(data.type==='places'){
       const listed=typeof this.places==='function'?await this.places():[];
       response={schema:PROTOCOL,id:data.id,ok:true,value:{places:viewPlaces(listed)}};
      }else{
       const key=placeKey(value);
       if(typeof this.openPlace!=='function'||!await this.openPlace(key))throw Error("This page isn't available here.");
       response={schema:PROTOCOL,id:data.id,ok:true,value:{opened:true}};
      }
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='invoke-at'){
      // One of this view's own references sent to the same program at another of its places (`invokeAt(key,
      // request)`; T-CC2, Alvin, 2026-12-14), as that place's own page sends it. The view names the place by a key
      // `places()` gave it; the container reads its places again and refuses any other, and the program there decides.
      if(!spec.runtime)throw Error('Only a confined view may send calls to its places.');
      const key=placeKey(value),request=value?.request;
      if(!this.compositionChannel)throw Error('This view has no mounted composition channel.');
      // The references this view's own release declares, and its source mode, as its own invoke takes them.
      if(!request||typeof request!=='object'||Array.isArray(request)||!(this.compositionChannel.bindings instanceof Map)
       ||!this.compositionChannel.bindings.has(request.compositionReference)||request.sourceMode!==this.compositionChannel.reference?.sourceMode)
       throw Error('Undeclared composition interaction.');
      if(typeof this.invokeAt!=='function')throw Error("This page can't send calls to its other places here.");
      const result=await this.invokeAt(key,request);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='save-file'){
      // A file the view hands the person (save_file.mjs): the container asks on its own card and saves it only on their
      // click. The view hears only that it was offered; one card shows at a time.
      const locale=this.context?.locale;
      if(!spec.runtime)throw Error(saveWord('confined',locale));
      const offer=fileOffer(value,locale);
      if(offer.open&&this.running)throw Error(ACTION_WORDS.fenced);
      if(this.offering)throw Error(saveWord('busy',locale));
      this.offering=true;
      let named='';try{named=typeof this.viewTitle==='function'?String(this.viewTitle()??'').trim():'';}catch{named='';}
      Promise.resolve((this.saveFile||saveCard)({view:named||frame.title||spec.title||'',name:offer.name,size:offer.size,locale,open:offer.open,shows:offer.shows}))
       .then(yes=>{if(yes==='open')return showFile(offer,locale);if(yes===true)saveBlob(offer);}).catch(()=>{}).finally(()=>{this.offering=false;});
      response={schema:PROTOCOL,id:data.id,ok:true,value:{offered:true}};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type.startsWith('call-')){
      // A call: the container asks the person and holds the media; the view gets the call's state only (call.mjs).
      const result=await this.callRequest(data.type,value,spec,frame);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(Object.hasOwn(INSTANCE_CALLS,data.type)){
      // Parameters and kept results belong to the mounted Phema instance in this Terminal.
      if(!this.compositionChannel)throw Error('This view has no mounted Phema instance.');
      const result=await this.compositionChannel[INSTANCE_CALLS[data.type]](value);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='invoke'&&Object.hasOwn(value||{},'compositionReference')){
      if(!this.compositionChannel)throw Error('This view has no mounted composition channel.');
      const result=await this.compositionChannel.invoke(value);
      response={schema:PROTOCOL,id:data.id,ok:true,value:result};
      if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
      return;
     }
     if(data.type==='invoke'){
      const proposal=await this.transport('propose',value,spec.mountId);
      if(proposal.requiresConfirmation){if(!await this.confirm(proposal,this.context))throw Error('Action declined');const id=await this.transport('confirm',value,spec.mountId);value={...value,confirmationId:id.confirmationId};}
     }
     if(data.type==='set-mode'){
      const proposal=await this.transport('mode-propose',value,spec.mountId);let confirmationId;
      if(proposal.requiresConfirmation){if(!await this.confirm(proposal,this.context))throw Error('Mode change declined');confirmationId=(await this.transport('mode-confirm',value,spec.mountId)).confirmationId;}
      value={mode:value,...(confirmationId?{confirmationId}:{})};
     }
     const result=await this.transport(data.type,value,spec.mountId);
     if(data.type==='set-mode'){this.onMode(data.value);this.context={...this.context,sourceMode:data.value};this.sourceMode=data.value;}
     response={schema:PROTOCOL,id:data.id,ok:true,value:result};
    }catch(error){response={schema:PROTOCOL,id:data.id,ok:false,error:error.message};}
    // The view's last call answered: a good moment for its container to keep a picture of it.
    finally{pending.delete(data.id);if(!pending.size&&this.frame===frame&&epoch===this.epoch)this.onSettled();}
    if(this.frame===frame&&epoch===this.epoch)this.port.postMessage(response);
   };this.port.start();frame.contentWindow.postMessage({schema:PROTOCOL,type:'connect',...(runtimeText?{spec}:{}),context:{...this.context,parameters:spec.parameters,sourceMode:spec.sourceMode,
    ...(this.compositionChannel?{operationTimeoutMs:this.compositionChannel.replyTimeoutMs}:{})}},'*',[channel.port2]);
   // The view's own script has started and has its port: its container's loading line ends here (release 0.3.1, W15),
   // not at the frame's load, when the script may still be starting.
   this.onStatus('Connected');
  };
  addEventListener('message',connect);
  const started=setTimeout(()=>{if(this.frame===frame&&epoch===this.epoch&&!this.port)this.onStatus(START_FAILED);},this.startTimeoutMs);
  this.cleanup=()=>{clearTimeout(started);removeEventListener('message',connect);};
  frame.addEventListener('load',()=>{this.onStatus('Mounted');});
  this.root.replaceChildren(frame);previous?.remove();
 }
 /** Ask the open view to take an action its reviewed manifest offers AI apps (`spec.aiActions`), and answer with the
  * view's reply value. The view runs it with the same functions a click runs. One action at a time; while it runs the
  * view can't schedule, run, stop or drop work unless the action's effect is `schedule` or `delete`. An answer that
  * doesn't come within `timeoutMs` is uncertain: the action may still have happened. */
 action(name,input,{by='',timeoutMs=120000}={}){
  return new Promise((resolve,reject)=>{
   const port=this.port,frame=this.frame,spec=this.spec;
   if(!port||!frame||!spec)throw Error(ACTION_WORDS.closed);
   const declared=typeof name==='string'?(Array.isArray(spec.aiActions)?spec.aiActions:[]).find(item=>item?.id===name):null;
   if(!declared)throw Error(ACTION_WORDS.undeclared);
   if(declared.effect==='delete'||declared.effect==='send')throw Error(ACTION_WORDS.never);
   const modes=Array.isArray(declared.sourceModes)?declared.sourceModes:['parameters'],mode=this.sourceMode||'parameters';
   if(!modes.includes(mode))throw Error(mode==='snapshot'?ACTION_WORDS.snapshot:ACTION_WORDS.live);
   if(this.running)throw Error(ACTION_WORDS.busy);
   let value;
   try{value=JSON.parse(JSON.stringify({action:name,input:input===undefined?{}:input,by:typeof by==='string'?by.replace(UNSAFE_ALL,' ').trim().slice(0,200):''}));}
   catch{throw Error(ACTION_WORDS.input);}
   if(JSON.stringify(value).length>MAX)throw Error(ACTION_WORDS.large);
   const id='action-'+(++this.actionSequence),wait=Number.isFinite(timeoutMs)&&timeoutMs>0?Math.min(timeoutMs,600000):120000;
   this.running={id,effect:declared.effect,frame,resolve,reject,timer:setTimeout(()=>this.finishAction(id,Error(ACTION_WORDS.late)),wait)};
   port.postMessage({schema:PROTOCOL,type:'action',id,value});
  });
 }
 // Ends the running action (any, when id is null) with its value or error; a late or foreign answer changes nothing.
 finishAction(id,error,value){
  const running=this.running;if(!running||(id!==null&&running.id!==id))return false;
  this.running=null;clearTimeout(running.timer);error?running.reject(error):running.resolve(value);return true;
 }
 actionReply(data,frame){
  const running=this.running;if(!running||running.frame!==frame||typeof data.id!=='string'||data.id!==running.id)return;
  if(data.ok===true){
   const value=data.value===undefined?null:data.value;let size=Infinity;try{size=JSON.stringify(value).length;}catch{}
   this.finishAction(running.id,size>MAX?Error(ACTION_WORDS.large):null,value);return;
  }
  const text=typeof data.error==='string'?data.error.replace(UNSAFE_ALL,' ').trim().slice(0,500):'';
  this.finishAction(running.id,Error(text||ACTION_WORDS.failed));
 }
 /** A bounded JPEG the confined frame draws of itself (confined/preview.mjs), as `{image, width, height}` covering the
  * frame, for its container's last-known-good preview. `limits` is at most {maxWidth: 960, maxHeight: 600,
  * maxBytes: 240000}, with an optional `background` colour that shows through the view's transparent areas. Only a
  * confined view draws one. It declines at once while one of its calls or an AI action is under way; the frame itself
  * declines until the view has started, while it is busy, shows a `role="alert"` or its own code has failed since its
  * last good call. The answer is checked against the limits before it is returned. One picture at a time. */
 preview(value={}){
  let limits;try{limits=previewLimits(value);}catch(error){return Promise.reject(error);}
  const port=this.port,frame=this.frame;
  if(!port||!frame||!this.spec?.runtime)return Promise.reject(Error(PREVIEW_WORDS.cannot));
  if(this.pending.size||this.running)return Promise.reject(Error(PREVIEW_WORDS.busy));
  if(this.previews.size)return Promise.reject(Error(PREVIEW_WORDS.drawing));
  const id='preview-'+(++this.previewSequence);
  return new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>{this.previews.delete(id);reject(Error(PREVIEW_WORDS.late));},this.previewTimeoutMs);
   this.previews.set(id,{frame,limits,timer,resolve,reject});
   port.postMessage({schema:PROTOCOL,type:'preview',id,value:limits});
  });
 }
 // A picture's answer from the frame that was asked; a late or foreign one changes nothing.
 previewReply(data,frame){
  const wait=typeof data.id==='string'?this.previews.get(data.id):null;if(!wait||wait.frame!==frame)return;
  this.previews.delete(data.id);clearTimeout(wait.timer);
  if(data.ok===true){try{wait.resolve(checkedPreview(data.value,wait.limits));}catch(error){wait.reject(error);}return;}
  const text=typeof data.error==='string'?data.error.replace(UNSAFE_ALL,' ').trim().slice(0,200):'';
  wait.reject(Error(text||PREVIEW_WORDS.failed));
 }
 setUnsaved(state){const before=JSON.stringify(this.unsaved);this.unsaved=state;if(JSON.stringify(state)!==before)try{this.onUnsaved(state);}catch{}}
 setKeeps(state){const before=JSON.stringify(this.keeps);this.keeps=state;if(JSON.stringify(state)!==before)try{this.onKeeps(state);}catch{}}
 /** Ask the open view to save its unsaved work with its own save step, before its container closes it. Answers
  * {saved: true} or {saved: false, reason}; it never rejects. A view that said nothing is unsaved answers saved at once.
  * An answer that doesn't come within `timeoutMs` (60 s) counts as not saved. */
 save({timeoutMs=60000}={}){
  if(!this.unsaved)return Promise.resolve({saved:true});
  const port=this.port,frame=this.frame;
  if(!port||!frame)return Promise.resolve({saved:false,reason:SAVE_WORDS.gone});
  if(!this.unsaved.canSave)return Promise.resolve({saved:false,reason:SAVE_WORDS.cannot});
  const id='save-'+(++this.saveSequence),wait=Number.isFinite(timeoutMs)&&timeoutMs>0?Math.min(timeoutMs,600000):60000;
  return new Promise(resolve=>{
   const timer=setTimeout(()=>{this.saves.delete(id);resolve({saved:false,reason:SAVE_WORDS.late});},wait);
   this.saves.set(id,{frame,timer,resolve});
   port.postMessage({schema:PROTOCOL,type:'save',id});
  });
 }
 saveReply(data,frame){
  const wait=typeof data.id==='string'?this.saves.get(data.id):null;if(!wait||wait.frame!==frame)return;
  this.saves.delete(data.id);clearTimeout(wait.timer);
  const answer=data.ok===true?saveAnswer(data.value):saveAnswer({saved:false,reason:data.error});
  if(answer.saved)this.setUnsaved(null);
  wait.resolve(answer);
 }
 endSaves(){for(const wait of this.saves.values()){clearTimeout(wait.timer);wait.resolve({saved:false,reason:SAVE_WORDS.gone});}this.saves.clear();}
 endPreviews(){for(const wait of this.previews.values()){clearTimeout(wait.timer);wait.reject(Error(PREVIEW_WORDS.gone));}this.previews.clear();}
 /** A call request from the confined frame: join, change, its pictures, or leave. Only a confined view that declares calls
  * (`spec.calls`, from its reviewed manifest's `phemacast:calls`) may join, and only the servers and media it declares. */
 async callRequest(type,value,spec,frame){
  const locale=this.context?.locale;
  if(type==='call-leave'){if(!this.callSession?.room)throw Error(callWord('none',locale));this.callSession.leave('left');return this.callSession.state();}
  // Call speech (W1): only in this view's own call; listening starts only after the person's own press (frame.mjs).
  // Background and noise (effects.mjs): the container's own panel, opened only from the person's own press (frame.mjs).
  if(type==='call-effects'){if(!this.callSession?.room||this.callSession.frame!==frame)throw Error(callWord('none',locale));return this.callSession.effects(value,value?.pressed===true&&!this.running);}
  // Cameras (call.mjs): the container's own list of this device's cameras, opened only from the person's own press.
  if(type==='call-camera'){if(!this.callSession?.room||this.callSession.frame!==frame)throw Error(callWord('none',locale));return this.callSession.camera(value,value?.pressed===true&&!this.running);}
  // Microphones and speakers (call.mjs): the container's own list of one kind, opened only from the person's own press.
  if(type==='call-devices'){if(!this.callSession?.room||this.callSession.frame!==frame)throw Error(callWord('none',locale));return this.callSession.devices(value,value?.pressed===true&&!this.running);}
  if(type==='call-listen'||type==='call-say'||type==='call-caption'){if(!this.callSession?.room||this.callSession.frame!==frame)throw Error(callWord('none',locale));
   // Captions turn on only from the person's press (frame.mjs), never by an AI app's action. While one runs, the view may
   // still say who agreed and whether anybody reads: somebody who stopped sharing is never kept.
   return type==='call-listen'?this.callSession.listen(value):type==='call-say'?this.callSession.say(value):this.callSession.caption(value,value?.pressed===true&&!this.running);}
  if(!spec.runtime)throw Error(callWord('confined',locale));
  const declaration=callDeclaration(spec.calls);
  if(!declaration)throw Error(callWord('undeclared',locale));
  if(!this.callAdapter||typeof this.callAdapter.client!=='function')throw Error(callWord('unavailable',locale));
  if(!this.callSession||this.callSession.frame!==frame){
   this.callSession=new CallSession({root:this.root,frame,client:this.callAdapter.client,...(this.callAdapter.consent?{consent:this.callAdapter.consent}:{}),...(this.callAdapter.allowKeep?{allowKeep:this.callAdapter.allowKeep}:{}),...(this.callAdapter.speech?{speech:this.callAdapter.speech}:{}),
    ...(this.callAdapter.effects?{effects:this.callAdapter.effects}:{}),
    // A sentence of captions for the view's own agent, through a reference its Phema declares, as the view's own call.
    ...(this.compositionChannel?{through:({reference,input})=>this.compositionChannel.invoke({compositionReference:reference,sourceMode:'parameters',input:{...input,request_key:Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('')}})}:{}),
    locale:()=>this.context?.locale||'en',title:()=>frame.title||spec.title||'',
    onState:state=>{if(this.frame===frame&&this.port&&this.callSession?.frame===frame)this.port.postMessage({schema:PROTOCOL,type:'call',value:state});}});
  }
  return type==='call-join'?this.callSession.join(value,declaration):type==='call-video'?this.callSession.video(value,declaration):this.callSession.set(value,declaration);
 }
 /** The call ends when its view closes or reloads. */
 endCall(reason){const session=this.callSession;this.callSession=null;if(session?.room)session.leave(reason);}
 /** The open view's call, for its container: its state, or null when it has none. */
 call(){return this.callSession?this.callSession.state():null;}
 pushEvent(value){if(this.port&&JSON.stringify(value).length<=MAX&&value?.schema==='phemacast:agent-event/1')this.port.postMessage({schema:PROTOCOL,type:'event',value});}
 /** The page's values changed (phemacast:parameters, release 0.3.1 H3): `{values}`, as the view's parameters() answers them. */
 pushParameters(value){
  const values=value?.values;if(!this.port||!values||typeof values!=='object'||Array.isArray(values)||JSON.stringify(values).length>MAX)return;
  this.port.postMessage({schema:PROTOCOL,type:'parameters',value:{values:structuredClone(values)}});
 }
 // A new theme (or other presentation field) reaches the open view without remounting it.
 updateContext(value){const context=presentationContext(value);this.context={...this.context,...context};this.port?.postMessage({schema:PROTOCOL,type:'context',context});}
 dispose(){this.endCall('closed');this.finishAction(null,Error(ACTION_WORDS.gone));this.endPreviews();this.endSaves();this.setUnsaved(null);this.setKeeps(null);this.spec=null;this.compositionChannel?.close();if(this.mountId)this.transport('close',{},this.mountId).catch(()=>{});this.epoch++;this.cleanup?.();this.port?.close();this.port=null;this.frame?.remove();this.frame=null;this.pending.clear();}
}
// The confirmation's own words, in the person's language. A field's words come with the operation (`phemacast:review`).
const CONFIRM_WORDS={
 en:{approve:'Approve',cancel:'Cancel',all:'Everything this sends',yes:'Yes',no:'No',none:'None'},
 'zh-Hant':{approve:'同意',cancel:'取消',all:'送出的完整內容',yes:'是',no:'否',none:'無'},
 'zh-Hans':{approve:'同意',cancel:'取消',all:'发送的完整内容',yes:'是',no:'否',none:'无'},
 ja:{approve:'承認',cancel:'キャンセル',all:'送信する内容のすべて',yes:'はい',no:'いいえ',none:'なし'},
 es:{approve:'Aprobar',cancel:'Cancelar',all:'Todo lo que se envía',yes:'Sí',no:'No',none:'Ninguno'},
 fr:{approve:'Approuver',cancel:'Annuler',all:'Tout ce qui est envoyé',yes:'Oui',no:'Non',none:'Aucun'}};
const languageOf=locale=>{const code=String(locale||'en');return /^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase();};
/** The fields the operation's publisher labelled, in its order. A name a person typed is never translated: only a value
 * the publisher listed has words of its own. A field without a label is in the full list under these. */
function labelledReview(value,review,say,words,root){
 const list=document.createElement('dl');Object.assign(list.style,{display:'grid',gridTemplateColumns:'max-content minmax(0,1fr)',gap:'3px 12px',margin:'0 0 10px'});
 for(const [name,label] of Object.entries(review.labels)){
  if(!Object.hasOwn(value,name))continue;
  const item=value[name],known=review.values?.[name]||{},key=document.createElement('dt'),detail=document.createElement('dd');
  key.textContent=say(label);key.style.opacity='.72';Object.assign(detail.style,{margin:'0',overflowWrap:'anywhere'});
  const nested=one=>one!==null&&typeof one==='object',show=one=>{
   if(nested(one)){const block=document.createElement('div');if(Array.isArray(one))renderReview(one,block);else labelledReview(one,review,say,words,block);detail.append(block);}
   else{const line=document.createElement('div');line.textContent=text(one);detail.append(line);}};
  const text=one=>one==null?'—':Object.hasOwn(known,String(one))?say(known[String(one)]):typeof one==='boolean'?(one?words.yes:words.no):String(one);
  if(Array.isArray(item)&&!item.length)detail.textContent=words.none;
  else if(Array.isArray(item)&&!item.some(nested))detail.textContent=item.map(text).join(', ');
  else for(const one of Array.isArray(item)?item:[item])show(one);
  list.append(key,detail);
 }
 root.append(list);
}
/** The container's question before a declared effect runs. An operation that published words for its fields
 * (`phemacast:review`) shows those, in the person's language and the container's colors, with everything it sends folded
 * under them; any other shows its whole input by field name. Only the person's own click approves. */
export function confirmationDialog(proposal,{locale='en',colors={}}={}){return new Promise(resolve=>{
 const language=languageOf(locale),words=CONFIRM_WORDS[language]||CONFIRM_WORDS.en,review=proposal.review,messages=review?.messages||{};
 const say=text=>(Object.hasOwn(messages,text)&&messages[text][language])||text;
 const dialog=document.createElement('dialog');const title=document.createElement('strong');const label=proposal.label||proposal.operationId;title.textContent=review?say(label):'Approve '+label;
 const fields=document.createElement('section'),row=document.createElement('div');
 const yes=document.createElement('button');yes.textContent=words.approve;const no=document.createElement('button');no.textContent=words.cancel;
 if(review){
  // The fields scroll; the question and its buttons stay in view however many there are.
  const color=(name,fallback)=>/^#[0-9a-f]{3,8}$/i.test(colors?.[name]||'')?colors[name]:fallback;
  const surface=color('host-surface','Canvas'),text=color('host-text','CanvasText'),accent=color('host-accent','AccentColor');
  dialog.setAttribute('data-operation-review','');
  Object.assign(dialog.style,{width:'min(460px,calc(100vw - 32px))',maxWidth:'none',maxHeight:'calc(100dvh - 40px)',boxSizing:'border-box',overflow:'hidden',padding:'14px 16px',border:'1px solid '+text,borderRadius:'8px',background:surface,color:text,font:'13px/1.5 system-ui,sans-serif',display:'flex',flexDirection:'column'});
  Object.assign(title.style,{fontSize:'15px',margin:'0 0 10px',flex:'none'});Object.assign(fields.style,{flex:'1 1 auto',minHeight:'0',overflow:'auto'});
  Object.assign(row.style,{display:'flex',gap:'8px',flex:'none',margin:'12px 0 0'});
  const button={padding:'5px 12px',borderRadius:'5px',border:'1px solid transparent',font:'inherit',cursor:'pointer'};
  Object.assign(yes.style,button,{background:accent,color:surface});Object.assign(no.style,button,{background:'transparent',color:text,borderColor:text});
  labelledReview(review.value,review,say,words,fields);
  const all=document.createElement('details'),summary=document.createElement('summary');summary.textContent=words.all;summary.style.cursor='pointer';all.append(summary);renderReview(proposal.input,all);fields.append(all);
 }else renderReview(proposal.input,fields);
 row.append(yes,no);
 yes.onclick=()=>{dialog.close();dialog.remove();resolve(true);};no.onclick=()=>{dialog.close();dialog.remove();resolve(false);};dialog.oncancel=event=>{event.preventDefault();no.click();};dialog.append(title,fields,row);document.body.append(dialog);dialog.showModal();yes.focus();
});}
