/** Trader View: the Traders the signed-in account owns, on Plaza and on this computer, and the chosen one's profile,
 * portrait, trading style, strategies, state and connections, which its owner edits in place, with its positions and
 * P&L from the Portfolio's ledger.
 *
 * Every Trader serves this view, and the one serving it reads nothing of its own for it: each Trader is asked through
 * the viewer's own Terminal and says itself whether the viewer owns it (list_view_channel.py). The list is phemacast's
 * list-detail kit; the edits are its declarative controls, so an AI app reaches them through the view's declared
 * actions (list_view_release.py AI_ACTIONS). The chosen Trader's detail has four tabs: Profile, Positions, P&L (release
 * 0.3 T10, book.mjs) and Org (org.mjs). A Trader on this computer's strategies each have their own settings, Start and
 * Stop in its Profile (release 0.3 T9, strategies.mjs).
 *
 * Traders on this computer are kept by Local Trader (Retis MAS Manager): one component keeps many, each listed on its
 * own (`id` is the component and the Trader's key there). Their owner makes them here, picks each one's Strategy
 * Producer from a dropdown grouped by where the Producers run, and removes them after a confirmation. */
import {mountListDetail,fieldsMarkup,escapeHTML,waitingLine} from '../../../phemacast/agent_view/kit/list-detail.mjs';
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';
import {wordsFor,translated,fill,ownName,shownName} from './words.mjs';
import {drawOrg,describedOrg,loadOrg} from './org.mjs';
import {strategiesPart,monitorKept} from './strategies.mjs';
import {bookPart} from './book.mjs';
import {ordersPart} from './orders.mjs';

export const REFERENCE='traders';
// The detail part's own reference to the same pulse: the Terminal runs one call at a time on a reference, so the
// list part and the detail part beside it each call through their own (list_view_contracts.DETAIL_REFERENCE).
export const DETAIL_REFERENCE='trader-detail';
export const STYLES=['adaptive','intraday','swing','position','long_term'];
export const TABS=['profile','positions','pnl','orders','org'];
export const SOURCES=['producer','template','library','monitor'];
export const PROFILE={name:100,brief_intro:2000,style:2000,personality:4000,preferences:4000};
// Trader View in two parts, the Traders beside the chosen one's tabs (Alvin, 2026-12-11: "every trader has his own
// strategies"): `list` draws only the list, `detail` only the chosen Trader, and the page names the chosen Trader in
// `set_owner` (phemacast/core/owner_sets.py), so the detail and the Strategy Monitor and Strategy Builder tabs beside
// it show that Trader's own. Drawn whole (no part), the view keeps its own choice, as before.
export const PARTS=['list','detail'];
export const OWNER='set_owner';
const OWNER_KEY=/^[A-Za-z0-9_-]{1,64}$/;
/** The key a Trader's own sets are kept under: its key in Local Trader, or its agent for a Trader on Plaza. */
export const ownerKey=row=>row.local?String(row.local):('p-'+String(row.agentId||'').replace(/[^A-Za-z0-9_-]/g,'-')).slice(0,64);
/** The page value naming a Trader: who keeps its own strategies (Local Trader, for a Trader on this computer). */
export const ownerValue=row=>({key:ownerKey(row),name:String(row.name||'').slice(0,160),keeper:row.local?String(row.agentId||''):''});
// Each part reads its own list of Traders, so a part that makes, saves or removes one marks the page (`traders_changed`),
// and the other part reads its list again: a removed Trader leaves the list, and a new or renamed one appears there.
export const CHANGED='traders_changed';
/** A new change mark: different from every earlier one, and short. */
export const changeMark=()=>(Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,10)).slice(0,40);
/** Whether the other part changed the Traders since this part last saw the page: its mark differs from the one seen and
 * isn't one this part set (`own`). `seen` is undefined until the part first reads the page, which it read its list for
 * anyway. */
export const changedElsewhere=(values,seen,own=new Set())=>{
 if(seen===undefined||!Object.hasOwn(values||{},CHANGED))return false;
 const mark=values[CHANGED]??null;return mark!==seen&&!own.has(mark);
};
/** The Trader the page names once one is removed: the first one left, or none. */
export const afterRemoval=rows=>rows.length?ownerValue(rows[0]):null;
const TRADING=['style','preferred_strategy','aggressiveness','risk_aversion','fill_alerts'];
// How many messages a Trader's fills send through Retis Notify (release 0.3 T5-3): one an order (the default) or each fill.
export const FILL_ALERTS=['order','each'];
const fillAlertsOf=trading=>FILL_ALERTS.includes(trading?.fill_alerts)?trading.fill_alerts:'order';
// Retis Notify's page in the site's catalog, where the person chooses what each sender may tell them (T5-2).
export const NOTIFY_PAGE='library:notify';
const MOST_STRATEGIES=16;
const LATE='Trader View waited too long for an answer.';
// A Trader's own refusal of a save made from an old copy (local/store.py Conflict, and a Trader on a Plaza's).
const STALE=/changed since you (?:opened|read) it/i;
/** Why a call failed, in the viewer's words where the view knows the reason. */
export function reasonText(error,words){
 const said=error?.message||String(error);
 return STALE.test(said)?words.changedMeanwhile:said===LATE?words.late:said;
}

/** A bridge call that settles within `ms` (the confined frame caps each timer at 30 s, so it waits in steps). The call
 * itself goes on: the error of one given up on says when it was answered after all (`settled`). */
export function limited(promise,ms=120000){
 return new Promise((resolve,reject)=>{
  let done=false,left=ms;const settled=Promise.resolve(promise).then(()=>{},()=>{});
  const tick=()=>{if(done)return;if(left<=0){done=true;reject(Object.assign(Error(LATE),{settled}));return;}const step=Math.min(left,30000);left-=step;setTimeout(tick,step);};
  tick();
  Promise.resolve(promise).then(value=>{if(!done){done=true;resolve(value);}},error=>{if(!done){done=true;reject(error);}});
 });
}
export function answered(reply){
 if(reply&&reply.error)throw Error(reply.error);
 const response=reply&&reply.response!==undefined?reply.response:reply;
 if(response&&response.status==='failed')throw Error(response.error||'No answer.');
 return response||{};
}

export const placeText=(row,words)=>row.place==='local'?words.thisComputer:words.plaza;
/** One Trader's identity in the list: a Trader on a Plaza by its agent, a Local Trader by its component and key. */
export const idOf=row=>row.id||row.agentId;

/** The Strategy Producers a Local Trader may read, as one dropdown: under a heading for each place when they run in
 * more than one (AGENTS.md, pickers choose the place first), with "none yet" first while the Trader has none. */
/** Why a strategy or template can't be added yet, in the viewer's words. */
export function notReadyWhy(item,words){return item&&item.needs==='setup'?words.templateNeedsSetup:words.notRunnable;}
/** The names an AI app may add from one source, for its error when it names none of them. */
export function addable(choices){const ready=(choices||[]).filter(item=>item.ready).map(item=>item.name);return ready.length?ready.slice(0,12).join(', '):'—';}
export function producerItems(producers,words,current=''){
 const rows=Array.isArray(producers)?producers:[],places=new Set(rows.map(item=>item.local===true));
 const items=rows.map(item=>({value:item.agentId,text:item.name,...(places.size>1?{group:item.local?words.thisComputer:words.plaza}:{})}));
 if(current&&!rows.some(item=>item.agentId===current))items.unshift({value:current,text:words.notReachable});
 return current?items:[{value:'',text:words.noProducerChoice},...items];
}
const producerNamed=(producers,id)=>(Array.isArray(producers)?producers:[]).find(item=>item.agentId===id);
/** A Local Trader's one connection, named from the Producers this account can use. */
export function localConnections(producer,producers){
 if(!producer)return [{role:'Strategy Producer',name:'',state:'missing'}];
 const found=producerNamed(producers,producer);
 return [{role:'Strategy Producer',name:found?found.name:'',state:found?'found':'unreachable'}];
}
export function stateText(row,words){
 const running=row.state.running?' · '+fill(words.stateRunning,row.state.running):'';
 return (row.state.trading==='on'?words.stateOn:words.stateOff)+running;
}
export function marketText(item,words){
 if(item.target==='ticker'&&item.ticker)return item.ticker;
 if(item.target==='tickers'&&item.instruments&&item.instruments.length)return item.instruments.join(', ');
 if(item.target==='stock_pool')return fill(words.pool,item.pool||'');
 return words.anyMarket;
}

/** An editable copy of one Trader. It remembers the Trader it was made `from`, and kept strategies what they were, so only
 * the person's own changes are sent, also once the Trader was read again beneath the form. */
export function draftOf(row){
 return {from:row,profile:{...row.profile},trading:{...row.trading},avatar:{action:'keep'},portrait:row.portrait||'',note:'',
  ...(row.local?{producer:row.producer||''}:{}),
  strategies:row.strategies.map(item=>({key:item.key,strategyId:item.strategyId,name:item.name,label:item.label,ticker:item.ticker,target:item.target,pool:item.pool,
   instruments:item.instruments,configured:item.configured,editable:!item.configured&&(item.target==='ticker'||item.target==='any'),
   original:{label:item.label,ticker:item.ticker}}))};
}

/** What is wrong with a draft, in the viewer's words, or ''. */
export function problemOf(draft,words){
 if(!String(draft.profile.name||'').trim())return words.noName;
 if(draft.strategies.length>MOST_STRATEGIES)return 'A Trader keeps at most 16 strategies.';
 if(draft.strategies.some(item=>/\s/.test(String(item.ticker||'').trim())))return 'A ticker has no spaces.';
 return '';
}

/** The changes a draft makes, as the Trader's trader_profile_update (or Local Trader's update) takes them; null when
 * nothing changed. Only a Local Trader sends a new Strategy Producer, named from `producers`. */
export function changesOf(row,draft,producers=[]){
 const changes={revision:row.revision},profile={},trading={},from=draft.from||row;
 for(const [field,limit] of Object.entries(PROFILE)){const value=String(draft.profile[field]??'').slice(0,limit);if(value!==from.profile[field])profile[field]=value;}
 if(Object.keys(profile).length)changes.profile=profile;
 for(const key of TRADING){
  if(key==='fill_alerts'?fillAlertsOf(draft.trading)!==fillAlertsOf(from.trading):draft.trading[key]!==from.trading[key])trading[key]=draft.trading[key];
 }
 if(Object.keys(trading).length)changes.trading=trading;
 const strategies=draft.strategies.map(item=>{
  const label=String(item.label||'').trim().slice(0,160),ticker=String(item.ticker||'').trim();
  if(item.key)return {key:item.key,...(label!==item.original.label?{label}:{}),...(item.editable&&ticker!==item.original.ticker?{ticker}:{})};
  return {strategy_id:item.strategyId,...(item.name?{name:item.name.slice(0,160)}:{}),...(item.producerName?{producer_name:item.producerName.slice(0,160)}:{}),
   ...(label?{label}:{}),...(ticker?{ticker}:{}),...(row.local&&SOURCES.includes(item.source)?{source:item.source}:{}),
   ...(row.local&&item.source==='library'&&item.library?{library:{place:item.library.place,id:item.library.id,name:String(item.library.name||item.name).slice(0,160)}}:{}),
   ...(row.local&&item.settings?{settings:item.settings}:{})};
 });
 const kept=strategies.length===from.strategies.length&&strategies.every((item,at)=>item.key===from.strategies[at].key&&Object.keys(item).length===1);
 if(!kept)changes.strategies=strategies;
 if(draft.avatar.action!=='keep')changes.avatar={...draft.avatar};
 if(row.local&&draft.producer&&draft.producer!==(from.producer||'')){
  const found=producerNamed(producers,draft.producer);
  changes.producer={agentId:draft.producer,...(found?{name:String(found.name).slice(0,160)}:{})};
 }
 return Object.keys(changes).length>1?changes:null;
}

/** The chosen Trader's detail as the kit's field groups: label over value, never an agent's identity. A Trader on this
 * computer draws its strategies in their own section (strategies.mjs), so `live` leaves them out here. Its cash and
 * positions are the Portfolio ledger's, in the Positions tab (D25), never its own count. */
export function groupsOf(row,words,locale,{live=false}={}){
 const s=row.state,missing=s.missing.map(name=>translated(name,locale)).join(', ');
 const groups=[
  {label:words.profile,fields:[{label:words.briefIntro,value:row.profile.brief_intro},{label:words.style,value:row.profile.style},
   {label:words.personality,value:row.profile.personality},{label:words.preferences,value:row.profile.preferences}]},
  {label:words.trading,fields:[{label:words.horizon,value:words.styles[row.trading.style]||row.trading.style},
   {label:words.preferredStrategy,value:row.trading.preferred_strategy},{label:words.aggressiveness,value:String(row.trading.aggressiveness)},
   {label:words.riskAversion,value:String(row.trading.risk_aversion)},
   {label:words.fillAlerts,value:words.fillAlertChoices[fillAlertsOf(row.trading)]}]},
  {label:words.strategies,fields:row.strategies.length?row.strategies.map((item,at)=>({label:(at+1)+'. '+shownName(item,words),
   value:marketText(item,words)+(item.label&&item.label!==item.name?' · '+ownName(item,words):'')+(item.configured?' · '+words.setUp:'')}))
   :[{label:'',value:words.noStrategies,wide:true}]},
  {label:words.status,fields:[{label:words.trading,value:s.trading==='on'?words.tradingOn:words.tradingOff},
   {label:words.decisions,value:s.decisions?words.available:missing?fill(words.needs,missing):words.unavailable},
   {label:words.running,value:String(s.running)},{label:words.automatic,value:s.automatic==='off'?words.tradingOff:s.automatic},
   {label:words.organization,value:s.organization}]},
  {label:words.connections,fields:row.connections.map(link=>({label:translated(link.role,locale),
   value:link.state==='missing'?words.notSet:link.name||words.notReachable}))},
  {label:words.where,fields:[{label:words.place,value:placeText(row,words)},{label:words.agent,value:row.agentName}]}];
 return live?groups.filter(group=>group.label!==words.strategies):groups;
}

/** What describe tells an AI app about one Trader. */
export function described(row,words,locale){
 return {name:row.name,where:placeText(row,words),state:stateText(row,words),profile:{...row.profile},
  trading:{horizon:words.styles[row.trading.style]||row.trading.style,preferred_strategy:row.trading.preferred_strategy,
   aggressiveness:row.trading.aggressiveness,risk_aversion:row.trading.risk_aversion,fill_messages:fillAlertsOf(row.trading)},
  strategies:row.strategies.map(item=>({name:item.name,label:item.label,market:marketText(item,words),...(item.configured?{own_parameters:true}:{})})),
  running:row.state.running,
  decisions:row.state.decisions,connections:row.connections.map(link=>({role:translated(link.role,locale),
   agent:link.state==='missing'?words.notSet:link.name||words.notReachable})),can_edit:row.canEdit};
}

const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=String(text);return node;};

export function mountTraders(root,{bridge,context:opened={}}){
 let context={...opened};
 const part=PARTS.includes(context.parameters?.part)?context.parameters.part:'';
 const locale=context.locale||'',words=wordsFor(locale);
 root.dataset.theme=context.theme==='light'?'light':'dark';
 // Gains read red where the viewer's locale reads them so, as the chart kit's candles do (kit/chart-math.mjs risesRed).
 const rises=globalThis.phemacastChart?.risesRed;
 root.dataset.rises=(typeof rises==='function'?rises(locale):/^(zh|ja|ko)\b/i.test(locale))?'red':'green';
 const kept=bridge.kept&&typeof bridge.kept.read==='function'?bridge.kept:null;
 const state={rows:[],places:[],producers:[],unanswered:0,loaded:false,loading:false,editing:null,draft:null,busy:false,
  catalogs:new Map(),adding:null,saving:false,creating:null,confirming:null,
  // The Org tab (org.mjs): each Trader's organizations as last read, and the organization chosen for it.
  tab:'profile',orgs:new Map(),orgChoice:new Map()};
 // The detail's tabs are Profile, Positions, P&L, Orders and Org; Positions and P&L read the Portfolio's ledger (book.mjs),
 // Orders the algo orders at the Trader's Order Processors (orders.mjs, release 0.3 T14).
 let serial=0;
 const requestKey=()=>typeof bridge.requestKey==='function'?String(bridge.requestKey()):'tv'+Date.now().toString(36)+(serial++).toString(36).padStart(6,'0');
 const reference=part==='detail'?DETAIL_REFERENCE:REFERENCE;
 const send=(operation,parameters,ms)=>limited(bridge.invoke({compositionReference:reference,sourceMode:context.sourceMode||'parameters',
  input:{operation,parameters,request_key:requestKey()}}),ms).then(answered).catch(error=>{throw Object.assign(Error(reasonText(error,words)),
   error?.settled?{settled:error.settled}:{},STALE.test(error?.message||'')?{old:true}:{});});
 const button=(into,name,text,run,enabled=true)=>{const holder=el('span','tl-button');into.append(holder);
  renderControls(holder,[{type:'button',name,text,enabled,events:{click:[{action:'refresh',reference}]}}],{onRefresh:run});return holder;};

 root.innerHTML='<div class="tl"></div><p class="tl-choose tl-muted" hidden></p>';
 if(part)root.querySelector('.tl').dataset.part=part;
 root.querySelector('.tl-choose').textContent=words.chooseTrader;
 // The detail part keeps its own places apart from the list's: both are kept for the same Phema.
 const view=mountListDetail(root.querySelector('.tl'),{name:part==='detail'?'trader-detail':'traders',label:words.traders,locale,kept,minList:180,minDetail:320,
  columns:[{key:'name',label:words.name},{key:'state',label:words.state,width:'auto',value:row=>stateText(row,words)},
   {key:'place',label:words.place,hidden:true,value:row=>placeText(row,words)}],
  shows:[{id:'all',label:words.all},{id:'plaza',label:words.onPlaza,test:row=>row.place==='plaza'},
   {id:'local',label:words.thisComputer,test:row=>row.place==='local'}],
  // Nothing is said in the rows while they load: the waiting line is, and an empty answer says so where to make one.
  key:row=>idOf(row),itemName:row=>row.name,empty:' ',
  search:row=>[row.name,placeText(row,words),stateText(row,words),...row.strategies.flatMap(item=>[shownName(item,words),item.label||item.name])].join(' '),
  // The list part draws no detail: the detail part beside it does. The detail part opens only the Trader the page names.
  ...(part==='list'?{detail:()=>{}}:{detail:(row,node)=>drawDetail(row,node)}),
  ...(part==='detail'?{autoSelect:false}:{}),
  onSelect:row=>chosen(row)});

 // --- in parts: the chosen Trader is the page's ----------------------------------------------------------------------
 let named=null,followTimer=null,stopped=false,seenMark,marks=false;
 const ownMarks=new Set();
 const chooseLine=root.querySelector('.tl-choose');
 const showChoose=()=>{chooseLine.hidden=!(part==='detail'&&!view.selected());};
 async function writeOwner(row){
  const value=ownerValue(row);
  if(!OWNER_KEY.test(value.key)||named===value.key)return;
  const before=named;named=value.key;
  // A choice the page didn't take isn't the page's: the next look (follow) tells it again, so the list and the detail
  // never stay on two Traders (T1 walk, 2026-12-22: one marked here, "Choose a Trader" beside it).
  try{await bridge.setParameters({[OWNER]:value});}catch(error){if(named===value.key)named=before;view.note(error?.message||String(error));}
 }
 /** Tell the other part the Traders changed here (made, saved or removed one), with the Trader the page names now when
  * that changed too (`owner`: a value, or null for none). A page from before the mark gets only its new Trader. */
 async function markChanged(owner){
  if(!part||typeof bridge.setParameters!=='function')return;
  const values={};
  if(marks){const mark=changeMark();ownMarks.add(mark);values[CHANGED]=mark;}
  if(owner!==undefined){values[OWNER]=owner;named=owner?owner.key:null;}
  if(!Object.keys(values).length)return;
  try{await bridge.setParameters(values);}catch(error){view.note(error?.message||String(error));}
 }
 /** A Trader chosen here (a click in the list, or an AI app's open in either part) becomes the page's. */
 function chosen(row){
  showChoose();
  if(part&&named!==undefined&&row&&ownerKey(row)!==named)writeOwner(row);
 }
 /** Open the Trader the page names; with none named yet, the list names its own choice. */
 async function follow(){
  if(!part||stopped||typeof bridge.parameters!=='function'||!state.loaded)return;
  let values;
  try{values=(await bridge.parameters())?.values||{};}catch{return;}
  if(stopped||!Object.hasOwn(values,OWNER))return;
  marks=Object.hasOwn(values,CHANGED);
  if(changedElsewhere(values,seenMark,ownMarks)){seenMark=values[CHANGED]??null;await readAgain();if(stopped)return;}
  else if(marks)seenMark=values[CHANGED]??null;
  const key=values[OWNER]?.key||'',row=key?state.rows.find(item=>ownerKey(item)===key):null;
  if(row){named=key;if(view.selectedKey()!==idOf(row))view.select(idOf(row));}
  else if(part==='list'&&view.selected())await writeOwner(view.selected());
  else if(part==='list'&&state.rows.length){named=null;view.select(idOf(state.rows[0]));}
  if(named===undefined)named=null;
  showChoose();
 }
 if(part){named=undefined;const look=()=>{follow().finally(()=>{if(!stopped)followTimer=setTimeout(look,1500);});};followTimer=setTimeout(look,300);}

 // --- the list: Refresh, New Trader on this computer, and where a Trader can be made when the account owns none -------
 const localPlace=()=>state.places.find(place=>place.place==='local'&&place.available===true&&Array.isArray(place.components)&&place.components.length);
 // The New Trader form's waiting line while the Trader is made. Every drawExtra takes the form off the page (a refresh,
 // the answer), so it stops the line first: a line left counting off the page is forgotten by the confined surface on a
 // long-open page (phemacast/agent_view/confined/surface.mjs sweep), and its next second would then fail.
 let creatingLine=null;
 function drawExtra(){
  creatingLine?.stop();creatingLine=null;
  const extra=view.panes.extra;extra.replaceChildren();
  const bar=el('div','tl-bar');extra.append(bar);
  button(bar,'refresh',words.refresh,()=>refresh(),!state.loading);
  const local=localPlace();
  if(local&&!state.creating)button(bar,'new_trader',words.newTrader,()=>{state.creating=blankCreate(local);drawExtra();},!state.loading&&!state.busy);
  if(state.creating)drawCreate(extra,local);
  if(!state.loaded||state.rows.length||state.creating)return;
  const panel=el('div','tl-make');panel.setAttribute('role','note');
  panel.innerHTML=`<p class="tl-none">${escapeHTML(words.noneYet)}</p><h4>${escapeHTML(words.createTitle)}</h4>`+state.places.map(place=>`<div class="tl-place"><b>${escapeHTML(place.place==='local'?words.createLocal:words.createPlaza)}</b> <span class="tl-muted">${escapeHTML(place.available?words.newTraderHint:words.notYet)}</span>${place.available?'':`<p>${escapeHTML(translated(place.reason||'',locale))}</p>`}</div>`).join('');
  extra.append(panel);
 }
 const blankCreate=local=>({name:'',style:'adaptive',producer:'',component:local?local.components[0].agentId:'',error:'',busy:false});
 /** A new Trader on this computer: its name, holding horizon and Strategy Producer, kept by the chosen Local Trader. */
 function drawCreate(into,local){
  const draft=state.creating,form=el('div','tl-create');into.append(form);
  form.append(el('h4','tl-group-title',words.newTrader));
  const components=local?local.components:[];
  const controls=[{type:'label',name:'new_name_label',text:words.name},
   {type:'textBox',name:'new_name',maxLength:PROFILE.name,enabled:!draft.busy,dataBindings:{text:{$param:'/name'}}},
   {type:'comboBox',name:'new_horizon',text:words.horizon,dropDownStyle:'dropDownList',enabled:!draft.busy,
    items:STYLES.map(value=>({value,text:words.styles[value]})),dataBindings:{selectedValue:{$param:'/style'}}},
   {type:'comboBox',name:'new_producer',text:words.strategyProducer,dropDownStyle:'dropDownList',enabled:!draft.busy,
    items:producerItems(state.producers,words),dataBindings:{selectedValue:{$param:'/producer'}}},
   ...(components.length>1?[{type:'comboBox',name:'new_component',text:words.keptBy,dropDownStyle:'dropDownList',enabled:!draft.busy,
    items:components.map(item=>({value:item.agentId,text:item.name})),dataBindings:{selectedValue:{$param:'/component'}}}]:[])];
  const fields=el('div','tl-group-body');form.append(fields);
  renderControls(fields,controls,{values:{name:draft.name,style:draft.style,producer:draft.producer,component:draft.component},
   onValues:values=>{for(const key of ['name','style','producer','component'])if(typeof values[key]==='string')draft[key]=values[key];}});
  const status=el('p',draft.error?'tl-error':'tl-status');status.setAttribute('role','status');form.append(status);
  let line=null;
  if(draft.busy)line=creatingLine=waitingLine(status,words.creating,locale);else{status.textContent=draft.error;status.hidden=!draft.error;}
  const actions=el('div','tl-actions tl-save');form.append(actions);
  button(actions,'create',words.create,()=>{line?.stop();createTrader(draft).catch(()=>{});},!draft.busy);
  button(actions,'cancel_new',words.cancel,()=>{line?.stop();state.creating=null;drawExtra();},!draft.busy);
 }
 async function createTrader(draft,{raise=false}={}){
  if(draft.busy)return null;
  if(!String(draft.name||'').trim()){draft.error=words.noName;if(state.creating===draft)drawExtra();if(raise)throw Error(words.noName);return null;}
  draft.busy=true;draft.error='';if(state.creating===draft)drawExtra();
  try{
   const producer=producerNamed(state.producers,draft.producer);
   const trader={profile:{name:draft.name.trim().slice(0,PROFILE.name)},trading:{style:STYLES.includes(draft.style)?draft.style:'adaptive'},
    ...(producer?{producer:{agentId:producer.agentId,name:String(producer.name).slice(0,160)}}:{})};
   const value=await send('traders_create',{component:draft.component,trader},120000);
   const made={...value.trader,connections:localConnections(value.trader.producer,state.producers)};
   state.rows=[...state.rows,made];
   if(state.creating===draft)state.creating=null;
   view.update(state.rows);view.select(idOf(made));drawExtra();
   await markChanged(ownerValue(made));
   return {made:made.name};
  }catch(error){
   draft.busy=false;draft.error=error?.message||String(error);if(state.creating===draft)drawExtra();
   if(raise)throw error;return null;
  }
 }
 let reading=null;
 function load(){return reading||=readTraders().finally(()=>{reading=null;});}
 /** Read the Traders again after they changed or a save was refused or late: once more when a read is already on its way,
  * since that one may have been answered before the change. */
 function readAgain(){return reading?reading.then(load):load();}
 /** Refresh marks the page, so the other part reads its Traders again too: the chosen one's detail beside the list. */
 function refresh(){markChanged();return load();}
 async function readTraders(){
  state.loading=true;drawExtra();
  const stop=view.wait(words.loading);
  try{
   const value=await send('traders_list',{},240000);
   state.rows=Array.isArray(value.traders)?value.traders:[];state.places=Array.isArray(value.places)?value.places:[];
   state.producers=Array.isArray(value.producers)?value.producers:[];
   state.unanswered=value.unanswered||0;state.loaded=true;
   if(state.editing&&!state.rows.some(row=>idOf(row)===state.editing)){state.editing=null;state.draft=null;}
   view.update(state.rows);
   if(state.unanswered)view.note(fill(state.unanswered===1?words.unansweredOne:words.unanswered,state.unanswered));
  }catch(error){stop();view.note(error?.message||String(error),true);}
  finally{state.loading=false;drawExtra();}
 }

 // --- the chosen Trader --------------------------------------------------------------------------------------------
 function drawDetail(row,node){
  const id=idOf(row);
  if(state.editing&&state.editing!==id){state.editing=null;state.draft=null;state.adding=null;}
  if(state.confirming&&state.confirming.id!==id)state.confirming=null;
  if(state.editing===id)return drawEdit(row,node);
  const tab=state.tab,profile=tab==='profile';
  if(book.shownFor!==id){if(book.shownFor&&tab==='positions')book.quiet();book.shownFor=id;}
  node.innerHTML=`<div class="tl-head"><div class="tl-portrait">${row.portrait||''}</div><div class="tl-title"><h3>${escapeHTML(row.name)}</h3>`
   +`<p class="tl-muted">${escapeHTML(placeText(row,words))} · ${escapeHTML(stateText(row,words))}</p></div><div class="tl-actions"></div></div>`
   +`<div class="tl-tabs" role="tablist"></div><div class="tl-confirm" hidden></div>`
   +(profile?fieldsMarkup(groupsOf(row,words,locale,{live:!!row.local}),{locale}):'');
  drawTabs(node.querySelector('.tl-tabs'));
  if(tab==='org')return drawOrg(node,row,orgHost);
  if(tab==='orders'){  // release 0.3 T14: each algo order with its progress and children
   const body=el('div','tl-book-tab');node.append(body);
   const waits=orders.draw(body,row);
   return ()=>{for(const line of waits)line.stop();};
  }
  if(tab==='positions'||tab==='pnl'){
   const body=el('div','tl-book-tab');node.append(body);
   const waits=tab==='positions'?book.drawPositions(body,row):book.drawPnl(body,row);
   return ()=>{for(const line of waits)line.stop();};
  }
  const waits=row.local?strategies.draw(node,row):[];
  if(row.local)strategies.watch();
  node.append(el('p','tl-muted tl-foot',row.local?words.localNote:words.consoleNote));
  if(row.canEdit)drawTeamAlerts(node);
  const tools=node.querySelector('.tl-actions'),busy=state.busy||!!state.confirming;
  if(row.canEdit)button(tools,'edit',words.edit,()=>{state.editing=id;state.draft=draftOf(row);state.adding=null;view.redraw();},!busy);
  // Removing is never an AI action (AGENTS.md): only a click here, then a second click to confirm, removes a Trader.
  if(row.local&&row.canEdit)button(tools,'remove_trader',words.removeTrader,()=>{state.confirming={id,error:''};view.redraw();},!busy);
  const confirm=state.confirming?drawConfirm(row,node.querySelector('.tl-confirm')):null;
  return ()=>{for(const line of waits)line.stop();if(confirm)confirm();};
 }
 /** Another page of the Terminal's catalogs, opened from the person's click; `elsewhere` says where to open it when this
  * container opens none. */
 async function openPage(key,elsewhere){if(typeof bridge.openPhema!=='function')throw Error(elsewhere);await bridge.openPhema(key);}
 /** Team alerts (release 0.3 T5): what a Trader's orders tell the person off their computer goes through Retis Notify,
  * where they choose the senders, the topics and the phones. This only opens it; nothing here adds a sender. */
 function drawTeamAlerts(node){
  const line=el('div','tl-alerts'),note=el('span','tl-muted',words.teamAlertsNote);
  line.append(el('strong','',words.teamAlerts),note);node.append(line);
  button(line,'open_notify',words.openNotify,async()=>{
   try{await openPage(NOTIFY_PAGE,words.notifyHere);}
   catch(error){note.textContent=String(error?.message||error);}
  });
 }
 /** Profile, Positions, P&L, Orders and Org, as buttons; the chosen one is kept in the Terminal with the view's other kept values. */
 function drawTabs(into){
  for(const [tab,text] of [['profile',words.tabProfile],['positions',words.tabPositions],['pnl',words.tabPnl],['orders',words.tabOrders],['org',words.tabOrg]]){
   const holder=button(into,'tab_'+tab,text,()=>setTab(tab),state.tab!==tab);
   holder.setAttribute('role','tab');holder.setAttribute('aria-selected',String(state.tab===tab));
   if(state.tab===tab)holder.classList.add('tl-tab-on');
  }
 }
 function setTab(tab){
  const before=state.tab;state.tab=TABS.includes(tab)?tab:'profile';
  // Live quotes only while Positions is shown (D26): leaving it ends the stream, and opening it reads the book again.
  if(before==='positions'&&state.tab!=='positions')book.quiet();
  const row=view.selected();
  if(row&&state.tab==='positions'&&before!=='positions')Promise.resolve().then(()=>book.load(row));
  if(state.tab!=='positions'&&state.tab!=='pnl')book.schedule();
  if(row&&state.tab==='orders'&&before!=='orders')Promise.resolve().then(()=>orders.load(row));
  if(state.tab!=='orders')orders.quiet();
  view.redraw();
  try{if(kept)Promise.resolve(kept.write('traders.tab',state.tab)).catch(()=>{});}catch{}
 }
 const orgHost={state,words,locale,send:(operation,parameters,ms)=>send(operation,parameters,ms),idOf,button,redraw:()=>view.redraw(),openPage};
 /** The strategies the Strategy Monitor keeps for a Trader: the page's, while the Monitor tab shows this Trader's (or the
  * view isn't in parts); else, for a Trader on this computer, the ones Local Trader keeps for it (the Monitor tab is
  * still switching, or isn't open). */
 async function monitorStrategies(row){
  const values=typeof bridge.parameters==='function'?(await bridge.parameters())?.values||{}:{};
  if(!part||!Object.hasOwn(values,OWNER)||!row?.local||values.strategies_owner?.key===ownerKey(row))return monitorKept(values);
  const kept=await send('traders_owner_set',{trader:row.agentId,local:row.local,part:'strategy_monitor'});
  return monitorKept({strategies:Array.isArray(kept.strategies)?kept.strategies:[]});
 }
 const partHost={state,words,locale,bridge,reference,send:(operation,parameters,ms)=>send(operation,parameters,ms),button,monitorStrategies,
  save:async(row,changes)=>saved(row,await save(row,changes)),
  redraw:()=>{if(!stopped)view.redraw();},selected:()=>view.selected(),context:()=>context,
  onEvent:typeof bridge.onEvent==='function'?listener=>bridge.onEvent(listener):null};
 const strategies=strategiesPart(partHost),book=bookPart(partHost),orders=ordersPart(partHost);
 function drawConfirm(row,box){
  const asked=state.confirming;box.hidden=false;box.setAttribute('role','alertdialog');
  box.append(el('p',undefined,fill(words.removeConfirm,row.name)));
  const status=el('p','tl-error');status.setAttribute('role','status');box.append(status);
  let line=null;
  if(asked.busy)line=waitingLine(status,words.removing,locale);else{status.textContent=asked.error||'';status.hidden=!asked.error;}
  const actions=el('div','tl-actions');box.append(actions);
  button(actions,'confirm_remove',words.removeTrader,()=>retireTrader(row,asked),!asked.busy);
  button(actions,'keep_trader',words.cancel,()=>{state.confirming=null;view.redraw();},!asked.busy);
  return ()=>line?.stop();
 }
 async function retireTrader(row,asked){
  if(asked.busy)return;
  asked.busy=true;asked.error='';view.redraw();
  try{
   await savedOrRead(send('traders_retire',{trader:row.agentId,local:row.local,revision:row.revision},120000),row);
   state.confirming=null;state.rows=state.rows.filter(item=>idOf(item)!==idOf(row));
   view.update(state.rows);drawExtra();
   // The page names a Trader that is still here, and the other part reads its list again.
   await markChanged(named===ownerKey(row)?afterRemoval(state.rows):undefined);
  }catch(error){asked.busy=false;asked.error=error?.message||String(error);if(state.confirming===asked)view.redraw();}
 }
 /** A titled group of the form; its controls go in the returned box, which renderControls redraws whole. */
 function section(into,title){const box=el('div','tl-group'),body=el('div','tl-group-body');box.append(el('h4','tl-group-title',title),body);into.append(box);return body;}
 function drawEdit(row,node){
  const draft=state.draft,busy=state.busy;
  node.replaceChildren();
  const form=el('div','tl-edit');node.append(form);
  const head=el('div','tl-head');form.append(head);
  const waits=[];
  // A chosen picture being drawn shows its waiting line in the portrait box drawn here, the one on the page (choosePicture).
  const picture=el('div','tl-portrait');head.append(picture);
  if(draft.drawing)waits.push(waitingLine(picture,words.drawing,locale));else picture.innerHTML=draft.portrait||'';
  const title=el('div','tl-title');title.append(el('h3',undefined,row.name));head.append(title);
  const tools=el('div','tl-actions');head.append(tools);
  button(tools,'choose_picture',words.choosePicture,()=>choosePicture(),!busy&&!draft.drawing);
  button(tools,'use_default',words.useDefault,()=>{draft.avatar={action:'default'};draft.portrait='';draft.note=words.portraitDefault;view.redraw();},!busy);
  const status=el('p','tl-status');status.setAttribute('role','status');status.textContent=state.saving?'':draft.note||'';
  status.hidden=!state.saving&&!draft.note;form.append(status);
  if(state.saving)waits.push(waitingLine(status,words.saving,locale));

  const profile=section(form,words.profile);
  renderControls(profile,[{type:'label',name:'name_label',text:words.name},{type:'textBox',name:'name',maxLength:PROFILE.name,enabled:!busy,dataBindings:{text:{$param:'/name'}}},
   {type:'label',name:'brief_intro_label',text:words.briefIntro},{type:'textBox',name:'brief_intro',maxLength:PROFILE.brief_intro,enabled:!busy,dataBindings:{text:{$param:'/brief_intro'}}},
   {type:'label',name:'style_label',text:words.style},{type:'textBox',name:'style',maxLength:PROFILE.style,enabled:!busy,dataBindings:{text:{$param:'/style'}}},
   {type:'label',name:'personality_label',text:words.personality},{type:'textBox',name:'personality',maxLength:PROFILE.personality,enabled:!busy,dataBindings:{text:{$param:'/personality'}}},
   {type:'label',name:'preferences_label',text:words.preferences},{type:'textBox',name:'preferences',maxLength:PROFILE.preferences,enabled:!busy,dataBindings:{text:{$param:'/preferences'}}}],
   {values:{...draft.profile},onValues:values=>{for(const [key,value] of Object.entries(values))if(key in PROFILE)draft.profile[key]=String(value??'');}});

  const trading=section(form,words.trading);
  renderControls(trading,[{type:'comboBox',name:'horizon',text:words.horizon,dropDownStyle:'dropDownList',enabled:!busy,
    items:STYLES.map(value=>({value,text:words.styles[value]})),dataBindings:{selectedValue:{$param:'/horizon'}}},
   {type:'label',name:'preferred_label',text:words.preferredStrategy},{type:'textBox',name:'preferred_strategy',maxLength:1000,enabled:!busy,dataBindings:{text:{$param:'/preferred_strategy'}}},
   {type:'numericUpDown',name:'aggressiveness',text:words.aggressiveness,minimum:0,maximum:100,increment:5,decimalPlaces:0,enabled:!busy,dataBindings:{value:{$param:'/aggressiveness'}}},
   {type:'numericUpDown',name:'risk_aversion',text:words.riskAversion,minimum:0,maximum:100,increment:5,decimalPlaces:0,enabled:!busy,dataBindings:{value:{$param:'/risk_aversion'}}},
   {type:'comboBox',name:'fill_alerts',text:words.fillAlerts,dropDownStyle:'dropDownList',enabled:!busy,
    items:FILL_ALERTS.map(value=>({value,text:words.fillAlertChoices[value]})),dataBindings:{selectedValue:{$param:'/fill_alerts'}}}],
   {values:{horizon:draft.trading.style,preferred_strategy:draft.trading.preferred_strategy,aggressiveness:draft.trading.aggressiveness,risk_aversion:draft.trading.risk_aversion,
     fill_alerts:fillAlertsOf(draft.trading)},
    onValues:values=>{
     if(STYLES.includes(values.horizon))draft.trading.style=values.horizon;
     if(typeof values.preferred_strategy==='string')draft.trading.preferred_strategy=values.preferred_strategy;
     for(const key of ['aggressiveness','risk_aversion'])if(Number.isInteger(values[key]))draft.trading[key]=values[key];
     if(FILL_ALERTS.includes(values.fill_alerts))draft.trading.fill_alerts=values.fill_alerts;
    }});

  if(row.local){
   const producer=section(form,words.strategyProducer);
   renderControls(producer,[{type:'comboBox',name:'strategy_producer',text:words.strategyProducer,dropDownStyle:'dropDownList',enabled:!busy,
     items:producerItems(state.producers,words,row.producer||''),dataBindings:{selectedValue:{$param:'/producer'}}}],
    {values:{producer:draft.producer||''},onValues:values=>{
     if(typeof values.producer==='string'&&values.producer!==draft.producer){draft.producer=values.producer;state.adding=null;view.redraw();}}});
  }

  const strategies=section(form,words.strategies);
  if(!draft.strategies.length)strategies.append(el('p','tl-muted',words.noStrategies));
  draft.strategies.forEach((item,at)=>drawStrategy(strategies,item,at,busy));
  drawAdding(strategies,row,busy,waits);

  const actions=el('div','tl-actions tl-save');form.append(actions);
  button(actions,'save',words.save,()=>saveForm(row),!busy);
  button(actions,'cancel',words.cancel,()=>{state.editing=null;state.draft=null;state.adding=null;view.redraw();},!busy);
  form.append(el('p','tl-muted tl-foot',row.local?words.localNote:words.consoleNote));
  // The detail's cleanup: a waiting line drawn here stops when the form is drawn again.
  return ()=>{for(const line of waits)line.stop();};
 }
 function drawStrategy(into,item,at,busy){
  const draft=state.draft,line=el('div','tl-strategy');into.append(line);
  const notes=[item.editable?'':marketText(item,words),item.configured?words.setUp:''].filter(Boolean);
  const name=el('div','tl-strategy-name');name.append(el('b',undefined,(at+1)+'. '+ownName(item,words)));
  if(notes.length)name.append(el('span','tl-muted',' · '+notes.join(' · ')));
  line.append(name);
  const fields=el('div','tl-strategy-fields');line.append(fields);
  renderControls(fields,[{type:'textBox',name:'label',placeholderText:words.label,maxLength:160,enabled:!busy,dataBindings:{text:{$param:'/label'}}},
   ...(item.editable?[{type:'textBox',name:'ticker',placeholderText:words.ticker+' · '+words.anyMarket,maxLength:80,enabled:!busy,dataBindings:{text:{$param:'/ticker'}}}]:[])],
   {values:{label:item.label||'',ticker:item.ticker||''},onValues:values=>{if(typeof values.label==='string')item.label=values.label;if(typeof values.ticker==='string')item.ticker=values.ticker;}});
  const move=(to)=>{const list=draft.strategies;if(to<0||to>=list.length)return;[list[at],list[to]]=[list[to],list[at]];view.redraw();};
  button(fields,'up',words.up,()=>move(at-1),!busy&&at>0);
  button(fields,'down',words.down,()=>move(at+1),!busy&&at<draft.strategies.length-1);
  button(fields,'remove',words.drop,()=>{draft.strategies.splice(at,1);view.redraw();},!busy);
 }
 /** The Strategy Producer a Trader's strategies come from: a Local Trader's as its owner has just picked it. */
 const producerOf=(row,draft=state.draft)=>row.local&&draft&&state.editing===idOf(row)?draft.producer||'':row.producer||'';
 function drawAdding(into,row,busy,waits){
  const draft=state.draft,box=el('div','tl-add'),producer=producerOf(row);into.append(box);
  if(!producer){box.append(el('p','tl-muted',row.local?words.pickProducer:words.noProducer));return;}
  if(!state.adding){button(box,'add_strategy',words.addStrategy,()=>{state.adding={from:'producer',choice:'',ticker:'',label:''};view.redraw();readChoices(row,producer,'producer');},!busy&&draft.strategies.length<MOST_STRATEGIES);return;}
  const adding=state.adding,choices=choicesFor(producer,adding.from);
  if(adding.error){box.append(el('p','tl-error',adding.error));button(box,'cancel_add',words.cancel,()=>{state.adding=null;view.redraw();});return;}
  // A Trader on this computer takes a strategy from its Producer's saved strategies, a template, the Strategy Builder
  // library in the person's AssetStorage (release 0.3 T9) or the Strategy Monitor tab beside it; a Trader on a Plaza only
  // a saved one.
  const from=row.local?[{type:'comboBox',name:'from',text:words.from,dropDownStyle:'dropDownList',enabled:!busy,
   items:[{value:'producer',text:words.fromProducer},{value:'template',text:words.fromTemplate},{value:'library',text:words.fromLibrary},
    {value:'monitor',text:words.fromMonitor}],
   dataBindings:{selectedValue:{$param:'/from'}}}]:[];
  if(!choices){
   if(from.length)renderControls(box,from,{values:{from:adding.from},onValues:values=>pickFrom(row,producer,values.from)});
   waits.push(waitingLine(box,words.loadingCatalog,locale));return;
  }
  if(!choices.length){
   if(from.length)renderControls(box,from,{values:{from:adding.from},onValues:values=>pickFrom(row,producer,values.from)});
   box.append(el('p','tl-muted',adding.from==='library'?words.noLibrary:adding.from==='template'?words.noTemplates:adding.from==='monitor'?words.noMonitor:words.noCatalog));
   button(box,'cancel_add',words.cancel,()=>{state.adding=null;view.redraw();});return;
  }
  if(!choices.some(item=>item.strategyId===adding.choice))adding.choice=(choices.find(item=>item.ready)||choices[0]).strategyId;
  // A Strategy Monitor strategy keeps its own tickers unless others are typed.
  const own=adding.from==='monitor'?(choices.find(item=>item.strategyId===adding.choice)?.instruments||[]):[];
  const market=adding.from==='producer'?[{type:'textBox',name:'ticker',placeholderText:words.ticker+' · '+words.anyMarket,maxLength:80,enabled:!busy,dataBindings:{text:{$param:'/ticker'}}}]
   :[{type:'textBox',name:'ticker',placeholderText:own.length?fill(words.ownTickers,own.slice(0,4).join(', ')):words.tickersHint,maxLength:400,enabled:!busy,dataBindings:{text:{$param:'/ticker'}}}];
  renderControls(box,[...from,{type:'comboBox',name:'strategy',text:words.chooseStrategy,dropDownStyle:'dropDownList',enabled:!busy,
    items:choices.map(item=>({value:item.strategyId,text:ownName(item,words),...(item.ready?{}:{disabled:true})})),dataBindings:{selectedValue:{$param:'/strategy'}}},
   ...market,{type:'textBox',name:'label',placeholderText:words.label,maxLength:160,enabled:!busy,dataBindings:{text:{$param:'/label'}}}],
   {values:{from:adding.from,strategy:adding.choice,ticker:adding.ticker,label:adding.label},onValues:values=>{
    if(typeof values.from==='string'&&values.from!==adding.from){pickFrom(row,producer,values.from);return;}
    if(typeof values.ticker==='string')adding.ticker=values.ticker;
    if(typeof values.label==='string')adding.label=values.label;
    // A Monitor strategy's own tickers show in the tickers box, so a new choice redraws the form.
    if(typeof values.strategy==='string'&&values.strategy!==adding.choice){adding.choice=values.strategy;if(adding.from==='monitor')view.redraw();}}});
  const chosen=choices.find(item=>item.strategyId===adding.choice);
  if(chosen&&!chosen.ready)box.append(el('p','tl-muted',notReadyWhy(chosen,words)));
  button(box,'add',words.add,()=>{
   const found=choices.find(item=>item.strategyId===adding.choice);if(!found||!found.ready)return;
   draft.strategies.push(newStrategy(found,adding,choices.producerName||''));
   state.adding=null;view.redraw();},!busy);
  button(box,'cancel_add',words.cancel,()=>{state.adding=null;view.redraw();},!busy);
 }
 /** What one source offers to add, once read: saved strategies, templates, library drawings or the Monitor tab's. */
 function choicesFor(producer,from){
  const catalog=state.catalogs.get(producer);
  if(from==='monitor'){if(!state.monitorKept)return null;const listed=[...state.monitorKept];listed.producerName=catalog?catalog.producerName:'';return listed;}
  if(from==='library'){const found=strategies.known(producer);if(!found)return null;
   const listed=found.library.map(item=>({strategyId:('library:'+item.id).slice(0,100),name:item.name,ready:true,library:item}));
   listed.producerName=catalog?catalog.producerName:'';return listed;}
  if(!catalog)return null;
  if(from==='template'){const listed=catalog.templates||[];listed.producerName=catalog.producerName;return listed;}
  return catalog;
 }
 /** The strategies the Strategy Monitor tab on this page keeps now (its page value). */
 async function readMonitor(row){
  state.monitorKept=await monitorStrategies(row);
  return state.monitorKept;
 }
 function readChoices(row,producer,from){
  const reading=from==='library'?strategies.sources(producer):from==='monitor'?readMonitor(row):loadCatalog(producer);
  reading.then(()=>view.redraw(),error=>{if(state.adding)state.adding.error=error?.message||String(error);view.redraw();});
  if((from==='library'||from==='monitor')&&!state.catalogs.has(producer))loadCatalog(producer).catch(()=>{});
 }
 function pickFrom(row,producer,from){
  if(!SOURCES.includes(from)||!state.adding)return;
  if(from==='monitor')state.monitorKept=null;
  state.adding={...state.adding,from,choice:''};view.redraw();readChoices(row,producer,from);
 }
 /** A strategy added to a draft: from a saved strategy with one ticker or any market, else with its tickers. */
 function newStrategy(found,adding,producerName){
  const source=SOURCES.includes(adding.from)?adding.from:'producer';
  const ticker=source==='producer'?adding.ticker.trim():'';
  const own=source==='monitor'?found.instruments||[]:[];
  const typed=source==='producer'?[]:String(adding.ticker||'').toUpperCase().split(/[\s,，、;]+/).filter(Boolean);
  if(!typed.length)typed.push(...own);
  return {strategyId:found.strategyId,name:found.name,producerName,label:String(adding.label||'').trim(),ticker,
   editable:true,source,...(found.library?{library:found.library}:{}),...(typed.length?{settings:{tickers:typed.slice(0,20)}}:{})};
 }
 async function loadCatalog(producer){
  if(state.catalogs.has(producer))return state.catalogs.get(producer);
  const listed=[],templates=[];let after=null,producerName='';
  for(let page=0;page<5;page++){
   const value=await send('traders_catalog',{producer,...(after?{after}:{})},120000);
   producerName=value.producerName||producerName;
   for(const item of Array.isArray(value.strategies)?value.strategies:[])if(!listed.some(seen=>seen.strategyId===item.strategyId))listed.push(item);
   if(!templates.length&&Array.isArray(value.templates))templates.push(...value.templates);
   if(!value.next)break;after=value.next;
  }
  listed.producerName=producerName;listed.templates=templates;state.catalogs.set(producer,listed);return listed;
 }
 /** A picture the owner chose, drawn as the Trader's portrait. The picker stays open as long as the person takes, and the
  * form may be drawn again meanwhile (the parts' follow loop, an AI app's refresh), so this keeps no node of the form:
  * the draft says it is drawing and drawEdit draws the waiting line in the portrait box on the page. A box kept from
  * before the pick would be off the page, and the confined surface forgets it on a long-open page
  * (phemacast/agent_view/confined/surface.mjs sweep). */
 async function choosePicture(){
  const draft=state.draft;let picked;
  try{picked=await bridge.pickImage();}catch(error){draft.note=error?.message||String(error);view.redraw();return;}
  if(!picked||!picked.content_base64||state.draft!==draft)return;
  draft.drawing=true;view.redraw();
  try{
   const value=await send('traders_portrait',{content_base64:picked.content_base64},60000);
   if(state.draft!==draft)return;
   draft.avatar={action:'replace',content_base64:picked.content_base64};draft.portrait=value.portrait||'';draft.note=words.portraitReady;
  }catch(error){draft.note=error?.message||String(error);}
  finally{draft.drawing=false;if(state.draft===draft)view.redraw();}
 }
 /** A save's answer. One refused or late has the page read the Traders again, so each shows as it is now with its right
  * buttons; the error's `read` settles once that read is done. One made from an old copy saved nothing (`old`). */
 async function savedOrRead(answer,row){
  try{return await answer;}catch(error){error.read=readAgain();if(error.settled)lookAgain(row,error.settled);throw error;}
 }
 /** A save this page gave up on may still go through (T1 walk, 2026-12-22: trading went on two minutes after the page
  * said it didn't). So look at the Trader again once that save is answered, and every 30 s for two minutes, until it has
  * changed; the page then shows it as it is. */
 function lookAgain(row,settled){
  const id=idOf(row);let over=false,left=4;
  const changed=()=>state.rows.find(item=>idOf(item)===id)?.revision!==row.revision;
  const look=async()=>{
   if(over||stopped)return;
   if(!changed()){await readAgain();if(over||stopped||!changed())return;}
   over=true;markChanged();view.redraw();
  };
  const next=()=>{if(over||stopped||left--<=0)return;setTimeout(async()=>{await look();next();},30000);};
  settled.then(look);next();
 }
 /** Send changes to one Trader. */
 const save=(row,changes)=>savedOrRead(send('traders_save',{trader:row.agentId,...(row.local?{local:row.local}:{}),changes},120000),row);
 /** Save a draft of one Trader to the Trader itself; the list shows its answer. */
 async function saveDraft(row,draft){
  const problem=problemOf(draft,words);if(problem)throw Error(problem);
  const changes=changesOf(row,draft,state.producers);if(!changes)return {saved:false,note:words.changed};
  const value=await save(row,changes),id=idOf(row);
  if(state.editing===id){state.editing=null;state.draft=null;state.adding=null;}
  const next=saved(row,value);
  return {saved:true,trader:next.name};
 }
 /** A Trader as its save answered: a Trader on a Plaza keeps the connections the list named; a Local Trader's one
  * connection is its new Producer. */
 function saved(row,value){
  const fresh=value.trader||{},id=idOf(row);
  const next=row.local?{...row,...fresh,id,agentName:row.agentName,connections:localConnections(fresh.producer,state.producers)}
   :{...row,...fresh,agentId:row.agentId,place:row.place,agentName:row.agentName,connections:row.connections,producer:row.producer||fresh.producer||''};
  state.rows=state.rows.map(item=>idOf(item)===id?next:item);
  view.update(state.rows);
  // The other part reads its list again; the page's own value takes a new name with it.
  markChanged(named===ownerKey(next)?ownerValue(next):undefined);
  return next;
 }
 async function saveForm(row){
  const draft=state.draft;
  if(state.busy)return;
  state.busy=state.saving=true;view.redraw();
  try{const result=await saveDraft(row,draft);if(!result.saved)draft.note=result.note;}
  catch(error){draft.note=error?.message||String(error);}
  finally{state.busy=state.saving=false;if(state.draft===draft)view.redraw();}
 }

 // --- what an AI app may ask (list_view_release.py AI_ACTIONS), with the steps a click takes ---------------------------
 function pick(name){
  const wanted=String(name||'').trim().toLowerCase();
  const row=!wanted?view.selected():state.rows.find(item=>item.name.toLowerCase()===wanted)||state.rows.find(item=>item.name.toLowerCase().includes(wanted));
  if(!row)throw Error(fill(words.missing,name||''));
  if(!row.canEdit)throw Error(words.notOwner);
  return row;
 }
 /** A Trader to read: any the viewer sees, the chosen one when none is named. */
 function pickSeen(name){
  const wanted=String(name||'').trim().toLowerCase();
  const row=!wanted?view.selected():state.rows.find(item=>item.name.toLowerCase()===wanted)||state.rows.find(item=>item.name.toLowerCase().includes(wanted));
  if(!row)throw Error(fill(words.missing,name||''));
  return row;
 }
 function producerByName(name){
  const wanted=String(name||'').trim().toLowerCase();
  const found=state.producers.find(item=>item.name.toLowerCase()===wanted)||state.producers.find(item=>item.name.toLowerCase().includes(wanted));
  if(!found)throw Error(fill(words.noProducerNamed,name||''));
  return found;
 }
 const actions={
  describe:async()=>{
   const chosen=view.selected();
   return {traders:state.rows.map(row=>({name:row.name,where:placeText(row,words),state:stateText(row,words),strategies:row.strategies.length})),
    loading:state.loading,...(chosen?{chosen:described(chosen,words,locale)}:{}),editing:!!state.editing,
    strategy_producers:state.producers.map(item=>({name:item.name,where:item.local?words.thisComputer:words.plaza})),
    can_make_here:!!localPlace(),
    ...(chosen&&chosen.local?{chosen_strategies:await strategies.actions.describe(chosen)}:{}),
    ...(state.loaded&&!state.rows.length?{make:state.places.map(place=>({where:place.place==='local'?words.createLocal:words.createPlaza,
     available:place.available===true,reason:translated(place.reason||'',locale)}))}:{})};
  },
  refresh:async()=>{await refresh();return {traders:state.rows.length};},
  describe_org:async(input={})=>{
   const row=pick(input.trader);
   if(!state.orgs.get(idOf(row))||state.orgs.get(idOf(row)).error)await loadOrg(row,orgHost);
   return {trader:row.name,...describedOrg(row,orgHost)};
  },
  create_trader:async(input={})=>{
   const local=localPlace();
   if(!local)throw Error(translated(state.places.find(place=>place.place==='local')?.reason||words.notYet,locale));
   const draft=blankCreate(local);draft.name=String(input.name||'');
   if(STYLES.includes(input.trading_style))draft.style=input.trading_style;
   if(input.strategy_producer)draft.producer=producerByName(input.strategy_producer).agentId;
   return createTrader(draft,{raise:true});
  },
  edit_trader:async(input={})=>{
   const row=pick(input.trader),draft=draftOf(row);
   if(input.strategy_producer){if(!row.local)throw Error(words.producerInConsole);draft.producer=producerByName(input.strategy_producer).agentId;}
   for(const field of Object.keys(PROFILE))if(typeof input[field]==='string')draft.profile[field]=input[field];
   if(STYLES.includes(input.trading_style))draft.trading.style=input.trading_style;
   if(typeof input.preferred_strategy==='string')draft.trading.preferred_strategy=input.preferred_strategy;
   for(const key of ['aggressiveness','risk_aversion'])if(Number.isInteger(input[key]))draft.trading[key]=input[key];
   if(FILL_ALERTS.includes(input.fill_messages))draft.trading.fill_alerts=input.fill_messages;
   return saveDraft(row,draft);
  },
  add_strategy:async(input={})=>{
   const row=pick(input.trader);
   if(!row.producer)throw Error(row.local?words.pickProducer:words.noProducer);
   const from=row.local&&SOURCES.includes(input.from)?input.from:'producer';
   await loadCatalog(row.producer);
   if(from==='library')await strategies.sources(row.producer);
   if(from==='monitor')await readMonitor(row);
   const choices=choicesFor(row.producer,from)||[],wanted=String(input.strategy||'').trim().toLowerCase();
   const found=choices.find(item=>item.name.toLowerCase()===wanted||ownName(item,words).toLowerCase()===wanted)||choices.find(item=>item.strategyId===input.strategy)
    ||choices.find(item=>item.name.toLowerCase().includes(wanted));
   if(!found)throw Error(fill(words.noStrategyNamed,input.strategy||'',addable(choices)));
   if(!found.ready)throw Error(fill(words.notReadyStrategy,found.name,notReadyWhy(found,words)));
   const draft=draftOf(row),tickers=Array.isArray(input.tickers)?input.tickers.join(', '):'';
   draft.strategies.push(newStrategy(found,{from,label:input.label||'',ticker:from==='producer'?String(input.ticker||''):tickers},choices.producerName||''));
   return saveDraft(row,draft);
  },
  // Release 0.3 T9 (D24): a strategy's settings, with an Allow card; and Stop, never Start (a run spends points).
  edit_strategy:async(input={})=>strategies.actions.edit(pick(input.trader),input),
  stop_strategy:async(input={})=>strategies.actions.stop(pick(input.trader),input),
  // Release 0.3 T10: reads of the Portfolio ledger's book for one Trader.
  describe_positions:async(input={})=>book.describePositions(pickSeen(input.trader)),
  describe_pnl:async(input={})=>book.describePnl(pickSeen(input.trader)),
  // Release 0.3 T14: reads only; Pause, Resume, Change and Cancel are the person's clicks on the Orders tab.
  describe_algo_orders:async(input={})=>orders.describe(pickSeen(input.trader),['active','ended'].includes(input.status)?input.status:'all'),
 };
 try{if(kept)Promise.resolve(kept.read('traders.tab')).then(tab=>{if(TABS.includes(tab)&&tab!=='profile'&&state.tab!==tab){state.tab=tab;view.redraw();}}).catch(()=>{});}catch{}
 load();
 return {actions,view,locale,
  /** Whether the person's click or form, or a read, is under way, which drawing the view again would cut off. */
  busy:()=>!!(state.loading||state.busy||state.editing||state.creating||state.confirming||strategies.busy()||state.book.exit||state.orders.ask),
  handleActions:bridgeActions=>view.handleActions(bridgeActions,{find:'find_traders',open:'open_traders'}),
  setContext(next){
   if(next&&next.theme)root.dataset.theme=next.theme==='light'?'light':'dark';
   // A new quote source chosen for the Phema (one source per schema) reads the shown book again from it.
   const before=JSON.stringify(context.dataSources||{});context={...context,...(next||{})};
   if(JSON.stringify(context.dataSources||{})!==before&&(state.tab==='positions'||state.tab==='pnl')){const row=view.selected();if(row)book.load(row);}
  },
  dispose(){stopped=true;clearTimeout(followTimer);creatingLine?.stop();strategies.stopTimer();book.dispose();orders.dispose();view.dispose();},
  state:()=>state};
}
/** Trader View in its frame. When the Terminal's language changes (`setContext`) the view is drawn again in it, as soon as
 * nothing under way would be cut off; `onOpen(traders)` runs for each drawing. */
export function openTraders(root,{bridge,context={},onOpen=()=>{}}){
 let now={...context},timer=null,traders;
 const open=()=>{traders=mountTraders(root,{bridge,context:now});onOpen(traders);};
 const follow=()=>{
  timer=null;
  if((now.locale||'')===traders.locale)return;
  if(traders.busy()){timer=setTimeout(follow,1000);return;}
  traders.dispose();open();
 };
 open();
 return {current:()=>traders,
  setContext(next){now={...now,...(next||{})};traders.setContext(next);if(!timer)follow();},
  dispose(){clearTimeout(timer);traders.dispose();}};
}
