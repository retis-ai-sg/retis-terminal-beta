/** Trader View's Strategies section for a Trader on this computer (release 0.3 T9): each strategy's settings, its Start
 * and Stop, and its run's state, last signal and orders.
 *
 * Settings are the strategy's tickers or stock pool, its template's parameters (drawn from the inputs the template
 * declares), the position size, the order type and the Order Processor that routes its orders to a venue; they are
 * kept by Local Trader with the strategy. Start asks the Trader for what the run needs (list_view_strategies.py
 * prepare), saves the strategy as running, and has the Terminal call the Trader's run step on a schedule
 * (bridge.schedule, as the Strategy Monitor's paper runs do); Stop saves it as stopped and stops the Terminal's run.
 * The step itself does nothing for a strategy saved as stopped, so an AI app's Stop (an edit, which may not touch the
 * Terminal's runs) takes effect at once and this view stops the Terminal's run afterwards (`reconcile`). An AI app never
 * starts a run: each step pays the Strategy Producer (D24). Orders go only while the Trader's trading switch is on,
 * which a new Trader has off; turning it on takes a second click. Start and Stop are drawn by view code (T9).
 *
 * Release 0.3 T13: Stop leaves a strategy's exits resting at the Venue. "Stop and close" (and "Close positions" for a
 * stopped strategy that still holds) asks first, then stops it and closes what it holds (`traders_strategy_close`):
 * view code for the person's click, never an AI action, since it sends orders even while trading is off. */
import {escapeHTML,waitingLine} from '../../../phemacast/agent_view/kit/list-detail.mjs';
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';
import {savedWork} from '../../../phemacast/agent_view/kit/saved.mjs';
import {fill,ownName,shownName,fieldTitle} from './words.mjs';
import {dateText} from './book.mjs';

export const RUN_PREFIX='trader.';
export const SIZE_MODES=['cash','quantity'];
export const ORDER_TYPES=['market','limit'];
const TICKER=/^[A-Z0-9][A-Z0-9.^=_-]{0,23}$/;
const BAR={s:1,m:60,min:60,h:3600,d:86400,wk:604800,mo:2592000};
const MOST_TICKERS=20,SHOWN_ORDERS=5,MOST_READ=16,RUNS_MS=30000;
// The Starts under way, as the Terminal keeps them with this view, and how long one that was cut off is said.
const CUT_MS=86400000;
// The sales "Stop and close" sent, by strategy, kept with the Browser until its next Start: {strategy key: {at, orders}}.
const MOST_CLOSES=20;

/** The Terminal's run of one strategy: its key there names the Trader on this computer and the strategy. */
export const runKey=(row,item)=>RUN_PREFIX+row.local+'.'+item.key;
/** The quotes source the viewer chose for this window ('' for the automatic choice): a template's strategy reads its
 * prices there, as the Positions tab does (one source per schema). */
export function priceSource(context){
 const row=context&&context.dataSources&&context.dataSources['market.quotes.v1'];
 return row&&typeof row.agentId==='string'?row.agentId:'';
}
/** The strategies the Strategy Monitor on this page keeps (its page value `strategies`), as Add strategy lists them:
 * a Trader runs only long strategies on one ticker at a time, with no other legs (`ready`). */
export function monitorKept(values){
 const kept=values&&Array.isArray(values.strategies)?values.strategies:[];
 return kept.filter(entry=>entry&&typeof entry.id==='string'&&entry.definition&&typeof entry.definition==='object').slice(0,100).map(entry=>{
  const definition=entry.definition;
  const ready=definition.side==='long'&&definition.scope!=='joint'&&!(Array.isArray(definition.execution_legs)&&definition.execution_legs.length)&&!definition.accounting;
  return {strategyId:entry.id.slice(0,100),name:String(definition.name||'').slice(0,160)||'—',ready,...(ready?{}:{needs:'runnable'}),
   instruments:Array.isArray(definition.instruments)?definition.instruments.filter(value=>typeof value==='string').slice(0,20):[],definition};
 });
}
/** Tickers typed into one box, separated by commas or spaces, as the Trader keeps them. */
export function tickersOf(text){
 return [...new Set(String(text||'').toUpperCase().split(/[\s,，、;]+/).filter(value=>TICKER.test(value)))].slice(0,MOST_TICKERS);
}
/** How often a run ticks: the strategy's bar, between one and fifteen minutes (as the Strategy Monitor's paper runs). */
export function every(interval,maxAge=900){
 const match=/^(\d+)(s|m|min|h|d|wk|mo)$/.exec(String(interval||'')),bar=match?Number(match[1])*BAR[match[2]]:86400;
 return Math.min(900,Math.max(60,Math.min(bar,Number(maxAge)||900)));
}
/** An editable copy of one strategy's settings. */
export function settingsDraft(item){
 const size=item.size||{};
 return {target:item.poolName?'pool':'tickers',tickers:(item.tickers&&item.tickers.length?item.tickers:item.ticker?[item.ticker]:[]).join(', '),
  pool:item.poolName||'',parameters:{...(item.parameters||{})},sizeMode:SIZE_MODES.includes(size.mode)?size.mode:'cash',
  sizeValue:size.value||'',orderType:ORDER_TYPES.includes(item.orderType)?item.orderType:'market',
  processor:item.processor?item.processor.agentId:'',error:'',busy:false};
}
/** What is wrong with a settings draft, in the viewer's words, or ''. */
export function settingsProblem(draft,words,pools=[]){
 if(draft.target==='pool'){if(!pools.some(pool=>pool.name===draft.pool))return words.choosePool;}
 else if(String(draft.tickers||'').trim()&&!tickersOf(draft.tickers).length)return words.badTickers;
 const value=String(draft.sizeValue||'').trim();
 if(value&&!(/^\d{1,15}(?:\.\d{1,8})?$/.test(value)&&Number(value)>0))return words.badSize;
 return '';
}
/** The settings a draft saves (Local Trader merges them over what it keeps; tickers and a pool replace each other). */
export function settingsOf(draft,{pools=[],processors=[],fields=[]}={}){
 const settings={};
 if(draft.target==='pool'){
  const pool=pools.find(item=>item.name===draft.pool);
  if(pool)settings.pool={name:pool.name.slice(0,160),symbols:pool.symbols.slice(0,50)};
 }else settings.tickers=tickersOf(draft.tickers);
 const parameters={};
 for(const field of fields){
  const value=draft.parameters[field.key];
  if(value===undefined||value===null||value==='')continue;
  if(field.type==='number'||field.type==='integer'){const number=Number(value);if(Number.isFinite(number))parameters[field.key]=field.type==='integer'?Math.round(number):number;}
  else if(field.type==='boolean')parameters[field.key]=value===true;
  else parameters[field.key]=String(value).slice(0,200);
 }
 if(fields.length)settings.parameters=parameters;
 const value=String(draft.sizeValue||'').trim();
 if(value)settings.size={mode:draft.sizeMode,value};
 settings.order_type=draft.orderType;
 const processor=processors.find(item=>item.agentId===draft.processor);
 if(processor)settings.processor={agentId:processor.agentId,name:String(processor.name).slice(0,160)};
 return settings;
}
/** Why a strategy can't start yet, or ''. */
export function startProblem(item,words){
 if(!item.instruments||!item.instruments.length)return words.needTickers;
 if(!item.size||!item.size.value)return words.needSize;
 return '';
}
/** The Order Processors as one dropdown, under a heading for each place when they run in more than one. */
export function processorItems(processors,words,current=''){
 const rows=Array.isArray(processors)?processors:[],places=new Set(rows.map(item=>item.local===true));
 const items=rows.map(item=>({value:item.agentId,text:item.name,...(places.size>1?{group:item.local?words.thisComputer:words.plaza}:{})}));
 if(current&&!rows.some(item=>item.agentId===current))items.unshift({value:current,text:words.notReachable});
 return [{value:'',text:words.signalsOnly},...items];
}
/** A strategy's run as the viewer reads it: what its owner saved (running or stopped) and what the Terminal does. */
export function runState(item,run){
 const wanted=item.run==='running',status=run?run.status:'';
 if(wanted&&status==='running')return 'running';
 if(wanted&&status==='paused')return 'paused';
 if(wanted)return 'notHere';
 return status==='running'?'stopping':'stopped';
}
export function runText(item,run,words,locale){
 const state=runState(item,run);
 if(state==='running'){
  const minutes=Math.round((run.everySeconds||900)/60),last=run.lastAt?clock(run.lastAt*1000,locale):'';
  return fill(words.runRunning,minutes)+(last?' · '+fill(words.lastTick,last):'');
 }
 if(state==='paused')return words.runPaused+(run.reason?words.reasonJoin+noteText(run.reason,words):'');
 return words['run_'+state]||state;
}
/** Why a running strategy's last step failed and when the Terminal tries again, or '' once a step went through. The
 * Terminal keeps the reason in the run's log; the page showed only the step's time (T1 walk, 2026-12-22). */
export function failedText(item,run,words,locale){
 if(!run||!run.failures||runState(item,run)!=='running')return '';
 const last=(Array.isArray(run.log)?run.log:[]).find(entry=>entry&&entry.status==='failed');
 return fill(words.stepFailed,last&&last.error?noteText(last.error,words):words.noReason)
  +(run.nextAt?' · '+fill(words.triesAgain,clock(run.nextAt*1000,locale)):'');
}
const sorted=value=>Array.isArray(value)?value.map(sorted):value&&typeof value==='object'
 ?Object.fromEntries(Object.keys(value).sort().map(key=>[key,sorted(value[key])])):value;
/** A short mark of the settings a strategy runs with, the same for the same settings whatever their order; its name and
 * description change nothing it does. */
export function settingsMark(definition){
 const {name,description,...rest}=definition||{};
 let a=0x811c9dc5,b=0x9e3779b9;
 for(const letter of JSON.stringify(sorted(rest))){const code=letter.codePointAt(0);a=Math.imul(a^code,0x01000193);b=Math.imul(b^code,0x85ebca6b)^(b>>>13);}
 return [a,b].map(value=>(value>>>0).toString(16).padStart(8,'0')).join('');
}
/** Whether a strategy's settings in the Strategy Monitor changed after its run started: a run keeps to the settings it
 * started with (T1 walk, 2026-12-22). `kept` is what the Monitor keeps now. Only this Start's own mark counts: until its
 * first step, the Terminal still has the carry of the Start before. */
export function changedSince(item,run,kept){
 const carry=run&&run.carry&&typeof run.carry==='object'?run.carry:{},state=runState(item,run);
 if(item.source!=='monitor'||(state!=='running'&&state!=='paused')||!carry.settings_mark)return false;
 if(run.startedAt&&!(Date.parse(carry.start)>=run.startedAt*1000-60000))return false;
 const found=(kept||[]).find(entry=>entry.strategyId===item.strategyId);
 return !!found&&settingsMark(found.definition)!==carry.settings_mark;
}
/** What the latest tick said for each ticker, and the orders it sent (newest first). */
export function signalsOf(run,words){
 const carry=run&&run.carry&&typeof run.carry==='object'?run.carry:{},shown=carry.signals||{};
 return Object.entries(shown).slice(0,MOST_TICKERS).map(([ticker,value])=>{
  const said=value.status==='signal'?(value.in&&!value.out?words.signalEntry:value.out?words.signalExit:words.signalHold):words.signalWaiting;
  return {ticker,text:said+(value.price?' · '+value.price:'')+(value.note?' · '+noteText(value.note,words):'')};
 });
}
/** A note the view knows from its first word, in the viewer's words; null for any other. */
function knownNote(said,words){
 const notes=words.notes||{};if(notes[said])return notes[said];
 for(const [pattern,text] of words.notePatterns||[]){const found=pattern.exec(said);if(found)return fill(text,...found.slice(1).map(value=>noteText(value,words)));}
 const known=Object.keys(notes).find(key=>said.startsWith(key+' '));
 if(known){const rest=said.slice(known.length+1),read=noteText(rest,words);return notes[known]+(read===rest?' ':'')+read;}
 return null;
}
/** A note the run wrote, in the viewer's words where the view knows it. A note with a reason after it ("VWAP has no
 * volume curve yet: … <the reason>") reads its own words in the viewer's language, then the reason, in the viewer's
 * words too when the view knows it, else as written. */
export const noteText=(note,words)=>{
 const said=String(note),known=knownNote(said,words);if(known!==null)return known;
 // A rule's own name, then why it stopped the order: the name stays as its owner wrote it, a colon in it included, so
 // the reason is the first part after a colon the view knows by itself.
 for(let at=said.indexOf(': ');at>0;at=said.indexOf(': ',at+2)){
  const rest=said.slice(at+2),read=knownNote(rest,words);if(read!==null)return said.slice(0,at)+'：'+read;
 }
 return note;
};
/** What becomes of a refused order while its strategy runs: the run asks for it again at `again_at` (seconds), and no more
 * after its last try (list_view_strategies.py refused_again). '' for any other, and once another signal took its place. */
export function askedAgain(order,run,words,locale){
 const refused=run&&run.carry&&run.carry.refused&&run.carry.refused[order.ticker];
 if(order.status!=='refused'||!refused||refused.event!==order.event)return '';
 return typeof refused.again_at==='number'?fill(words.asksAgain,clock(refused.again_at*1000,locale)):words.asksNoMore;
}
const clock=(at,locale)=>dateText(at,locale,{hour:'2-digit',minute:'2-digit'});
/** An order still at work, as the Order Processor says it. */
const WORKING=new Set(['working','partially_filled']);
/** What a run's order says, to tell whether the run read it again since. */
export const orderWord=order=>[order.status,order.filled,order.net,order.closing===true].join(' ');
/** A run with its working orders, and what it holds, as their Order Processors last said (`latest`: order id → {from, said}).
 * A run reads its orders only as it steps, minutes apart, and a stopped one never steps again. Its own word stands once
 * it read the order after that answer (`from` is no longer what it says). */
export function withLatest(run,latest){
 const carry=run&&run.carry&&typeof run.carry==='object'?run.carry:null;
 if(!carry||!Array.isArray(carry.orders)||!latest.size)return run;
 const held={...(carry.held||{})};
 const orders=carry.orders.map(order=>{
  const found=latest.get(order.order);
  if(!found||!found.said||!WORKING.has(order.status)||found.from!==orderWord(order))return order;
  held[order.ticker]=String(Number(((Number(held[order.ticker])||0)+Number(found.said.net)-(Number(order.net??order.filled)||0)).toFixed(8)));
  const {hold,...before}=order;  // whether its Venue holds it is only in the latest word
  return {...before,...found.said};
 });
 return {...run,carry:{...carry,orders,held}};
}
/** A run with the sales "Stop and close" sent for its strategy (`closes`), and what it holds after them: they go out once
 * the run has stopped, so its own list never had them (T1 walk on other stocks, 2026-12-23). The next Start's first step
 * reads them from the Order Processors, and then its own word stands. */
export function withCloses(run,closes){
 const carry=run&&run.carry&&typeof run.carry==='object'?run.carry:null,rows=Array.isArray(closes)?closes:[];
 if(!carry||!rows.length)return run;
 const orders=Array.isArray(carry.orders)?carry.orders:[],known=new Set(orders.map(order=>order.order));
 const added=rows.filter(order=>order&&order.order&&!known.has(order.order));if(!added.length)return run;
 const held={...(carry.held||{})};
 for(const order of added)held[order.ticker]=String(Number(((Number(held[order.ticker])||0)+(Number(order.net)||0)).toFixed(8)));
 return {...run,carry:{...carry,orders:[...orders,...added],held}};
}
/** The sales a close's answer carries, as a run keeps its orders. */
export const closesOf=value=>(Array.isArray(value&&value.closed)?value.closed:[]).map(line=>line.order).filter(order=>order&&typeof order.order==='string'&&order.order);
/** A strategy as it reads while its Start is under way: saved as running, its run not in the Terminal yet. For that second
 * it read "running, but not in this Terminal window: Stop, then Start here". */
export const whileStarting=(item,run,starting)=>starting&&runState(item,run)==='notHere'?{...item,run:'stopped'}:item;
export function ordersOf(run){
 const carry=run&&run.carry&&typeof run.carry==='object'?run.carry:{};
 return (Array.isArray(carry.orders)?carry.orders:[]).slice(-SHOWN_ORDERS).reverse();
}
export function orderText(order,words){
 const side=order.side==='buy'?words.buy:words.sell,type=order.type==='limit'&&order.price?fill(words.limitAt,order.price):words.marketOrder;
 const status=words['order_'+order.status]||order.status||'';
 const filled=Number(order.filled)>0?' · '+fill(words.filledAt,order.filled,order.average||''):'';
 // A bracket (T13): its exits rest while it holds, and what it still holds once an exit or a close sold part of it.
 const working=order.status==='working'||order.status==='partially_filled';
 const bracket=order.kind!=='bracket'?'':(order.closing&&working?' · '+words.closing:working&&Number(order.net)>0?' · '+words.withExits:'')
  +(order.net!==undefined&&Number(order.net)!==Number(order.filled)?' · '+fill(words.holds,order.net):'');
 // Why it waits at its Venue (P6), or why it was refused (release 0.3.5: a Venue on another time than its organization's).
 const why=working&&order.hold?' · '+noteText(order.hold,words):order.status==='rejected'&&order.why?' · '+noteText(order.why,words):'';
 return `${side} ${order.quantity} ${order.ticker} · ${type} · ${status}${filled}${bracket}${order.note?' · '+noteText(order.note,words):''}${why}`;
}
/** What a run's carry holds, ticker by ticker (only what is above zero). */
export function heldOf(run){
 const held=run&&run.carry&&typeof run.carry==='object'&&run.carry.held&&typeof run.carry.held==='object'?run.carry.held:{};
 return Object.fromEntries(Object.entries(held).filter(([,value])=>Number(value)>0));
}
/** The Order Processors "Stop and close" reads a strategy's orders from: those its orders went to, and its own. */
export function closeProcessors(item,run){
 const orders=run&&run.carry&&Array.isArray(run.carry.orders)?run.carry.orders:[];
 return [...new Set([...orders.map(order=>order&&order.processor).reverse(),item.processor&&item.processor.agentId].filter(value=>typeof value==='string'&&value))].slice(0,4);
}
/** What "Stop and close" sent, in the viewer's words. */
export function closedText(value,words){
 const lines=Array.isArray(value&&value.closed)?value.closed:[];
 if(!lines.length)return (value&&value.unread&&value.unread.length?value.unread.join(' '):words.nothingToClose);
 const said=line=>fill(words['closed'+line.action[0].toUpperCase()+line.action.slice(1)]||'{0} {1}',line.quantity,line.ticker);
 const sent=lines.filter(line=>line.status!=='refused').map(said),refused=lines.filter(line=>line.status==='refused').map(line=>
  // No answer in time is not a refusal: the Order Processor may have taken it. It keeps one order for each request, so
  // closing again never sells twice.
  /Timeout$/.test(line.note||'')?fill(words.closedLate,said(line)):fill(words.closedRefused,said(line),noteText(line.note||'',words)));
 return [sent.length?fill(words.closedSaid,sent.join(words.listJoin||', ')):'',...refused,...(value.unread||[])].filter(Boolean).join(' ');
}
/** Whether a Start pressed on `item` still runs the same: every setting of the strategy and its Producer as they were, and
 * a trading switch nobody turned on since. Its label, and what the Trader's other strategies do, make no difference. */
export function startsAs(row,item,now,kept){
 const what=(trader,strategy)=>JSON.stringify([trader.producer,{...strategy,run:'',label:''}]);
 const trades=trader=>trader.trading?.allow_execution===true;
 return what(row,item)===what(now,kept)&&(trades(row)||!trades(now));
}
const sourceText=(item,words)=>item.source==='library'?words.fromLibrary:item.source==='template'?words.fromTemplate:item.source==='monitor'?words.fromMonitor:words.fromProducer;
/** One strategy as describe tells an AI app. */
export function describedStrategy(item,run,words,locale,kept=[]){
 const failed=failedText(item,run,words,locale);
 return {name:item.label||item.name,strategy:item.name,from:sourceText(item,words),tickers:item.instruments||[],
  ...(item.poolName?{stock_pool:item.poolName}:{}),parameters:{...(item.parameters||{})},
  size:item.size?{mode:item.size.mode==='quantity'?'shares':'cash',value:item.size.value}:null,order_type:item.orderType||'market',
  order_processor:item.processor?item.processor.name:'',run:runText(item,run,words,locale),
  ...(failed?{last_step:failed}:{}),...(changedSince(item,run,kept)?{settings_changed:words.settingsChanged}:{}),
  signals:signalsOf(run,words),orders:ordersOf(run).map(order=>[orderText(order,words),runState(item,run)==='running'?askedAgain(order,run,words,locale):''].filter(Boolean).join(' · '))};
}

const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=String(text);return node;};

/** The Strategies section and its actions. `host`: {state, words, locale, bridge, send, button, redraw, save(row,changes),
 * reference}. A save that was refused or late reads the Traders again (traders.mjs savedOrRead). */
export function strategiesPart(host){
 const {state,words,locale,bridge}=host;
 const part=state.strategy={runs:[],runsAt:0,runsError:'',setting:null,sources:new Map(),templates:new Map(),busy:new Map(),busyAt:new Map(),
  confirmTrading:null,tradingSaid:null,confirmClose:null,latest:new Map(),readOrders:null,ordersWhy:null,note:new Map(),said:new Map(),closes:new Map(),lateStops:new Set(),cut:new Map(),monitor:null,monitorReading:false,timer:null,closed:false};
 const hasRuns=typeof bridge.runs==='function'&&typeof bridge.schedule==='function'&&typeof bridge.stopRun==='function';
 const runOf=(row,item)=>withLatest(withCloses(
  part.runs.find(run=>run.key===runKey(row,item)&&run.compositionReference===host.reference)||null,part.closes.get(item.key)?.orders),part.latest);

 async function readRuns(){
  if(!hasRuns)return;
  try{const value=await bridge.runs();part.runs=Array.isArray(value?.runs)?value.runs:[];part.runsError='';forgetCloses();}
  catch(error){part.runsError=error?.message||String(error);}
  part.runsAt=Date.now();
 }
 /** What the Strategy Monitor keeps now for the shown Trader, read only while a strategy from it runs here. */
 async function readMonitor(){
  const row=host.selected();
  if(!row||!row.local||typeof host.monitorStrategies!=='function'||state.busy||part.busy.size||part.confirmTrading?.busy||part.confirmClose?.busy)return;
  if(!comparable(row))return;
  // One that can't be read is tried again with the next look, never at each drawing.
  let kept=[];try{kept=await host.monitorStrategies(row);}catch{}
  part.monitor={row:row.id,kept};
 }
 const comparable=row=>row.strategies.some(item=>item.source==='monitor'&&runOf(row,item)?.carry?.settings_mark);
 const monitorOf=row=>part.monitor&&part.monitor.row===row.id?part.monitor.kept:[];
 // A Start takes three steps, and closing this page (another tab of it is enough) ends them midway without a word (T1
 // walk, 2026-12-22). So the Terminal keeps which Starts are under way; one found here when the page opens was cut off,
 // and its strategy says so until it is started or stopped. Nothing goes on by itself: a run spends points.
 const kept=bridge.kept&&typeof bridge.kept.read==='function'&&typeof bridge.kept.write==='function'?bridge.kept:null;
 const starting=new Map();
 // Both are read before they are written, so none that can't be read is replaced; releases until 2026-12-24 kept them under
 // the `first` names (kit/saved.mjs).
 const byKey=value=>!!value&&typeof value==='object'&&!Array.isArray(value),both=(now,before)=>({...before,...now});
 const savedStarting=savedWork(kept,{name:'traders.saved.starting',first:'traders.starting',check:byKey,join:both,adopt:value=>{
  for(const [key,at] of Object.entries(value))if(typeof at==='number'&&Date.now()-at<CUT_MS&&!starting.has(key))part.cut.set(key,at);
  if(part.cut.size)host.redraw();
 }});
 const savedCloses=savedWork(kept,{name:'traders.saved.closes',first:'traders.closes',check:byKey,join:both,adopt:value=>{
  for(const [key,closed] of Object.entries(value))if(closed&&typeof closed.at==='number'&&Array.isArray(closed.orders)&&!part.closes.has(key))part.closes.set(key,closed);
  if(part.closes.size){forgetCloses();host.redraw();}
 }});
 const keepStarting=()=>savedStarting.keep(()=>Object.fromEntries([...part.cut,...starting]));
 const forgetCut=key=>{if(part.cut.delete(key))keepStarting();};
 const writeCloses=()=>savedCloses.keep(()=>Object.fromEntries([...part.closes].slice(-100)));
 /** Keep what a close sold beside what earlier ones sold since the strategy's last Start. */
 const keepCloses=(item,orders)=>{
  if(!orders.length)return;
  const earlier=(part.closes.get(item.key)?.orders||[]).filter(order=>!orders.some(each=>each.order===order.order));
  part.closes.delete(item.key);part.closes.set(item.key,{at:Date.now(),orders:[...earlier,...orders].slice(-MOST_CLOSES)});writeCloses();
 };
 /** Drop the sales a later Start's run has read from its Order Processors: its own orders and holdings count them now. */
 function forgetCloses(){
  let gone=false;
  for(const [key,closed] of part.closes)if(part.runs.some(run=>String(run.key).endsWith('.'+key)&&run.compositionReference===host.reference
   &&Date.parse(run.carry?.start)>closed.at&&run.carry.reconcile!==true)){part.closes.delete(key);gone=true;}
  if(gone)writeCloses();
 }
 savedCloses.open();savedStarting.open();
 /** A Trader's orders that still work, as far as this page knows, those read longest ago first. */
 const workingOrders=row=>row.strategies.flatMap(item=>{const run=runOf(row,item);
  return (Array.isArray(run?.carry?.orders)?run.carry.orders:[]).filter(order=>WORKING.has(order.status)&&order.order&&order.processor);})
  .sort((a,b)=>(part.latest.get(a.order)?.at||0)-(part.latest.get(b.order)?.at||0));
 /** Read those last read at `before` or earlier from their Order Processors. The view's calls go one at a time, so no read
  * starts while a click of the person's waits; each click reads them once it is done. */
 function readOrders(row,before=Date.now()){
  if(part.readOrders)return part.readOrders;
  if(state.busy||part.busy.size||part.confirmTrading?.busy||part.confirmClose?.busy||part.setting?.draft.busy)return null;
  const wanted=workingOrders(row).filter(order=>(part.latest.get(order.order)?.at||0)<=before).slice(0,MOST_READ);
  if(!wanted.length)return null;
  const at=Date.now(),own=new Map([...part.runs.flatMap(run=>Array.isArray(run.carry?.orders)?run.carry.orders:[]),...[...part.closes.values()].flatMap(closed=>closed.orders)].map(order=>[order.order,orderWord(order)]));
  for(const order of wanted)part.latest.set(order.order,{...part.latest.get(order.order),at,reading:true});
  part.readOrders=(async()=>{
   let said=new Map();
   try{
    const value=await host.send('traders_strategy_orders',{trader:row.agentId,local:row.local,
     orders:wanted.map(order=>({processor:order.processor,order_id:order.order}))},120000);
    said=new Map((Array.isArray(value.orders)?value.orders:[]).map(order=>[order.order,order]));
    part.ordersWhy={id:row.id,text:(Array.isArray(value.unread)?value.unread:[]).join(' ')};
   }catch(error){part.ordersWhy={id:row.id,text:error?.message||String(error)};}
   for(const order of wanted){const answer=said.get(order.order),kept=part.latest.get(order.order);
    part.latest.set(order.order,answer?{at,said:answer,from:own.get(order.order)}:{...kept,reading:false});}
   part.readOrders=null;
  })();
  return part.readOrders;
 }
 /** Read the shown Trader's working orders and draw them, each with the seconds of its read in its own line. */
 async function followOrders(before){
  const row=host.selected();
  if(!row||!row.local||state.tab!=='profile'||state.editing||part.setting||part.readOrders)return;
  const read=readOrders(row,before);if(!read)return;
  host.redraw();await read;if(!part.setting)host.redraw();
 }
 /** Every 30 s while a Trader on this computer is shown: its runs as the Terminal has them; never while hidden. */
 function watch(){
  if(part.timer||part.closed)return;
  part.timer=setTimeout(async()=>{
   part.timer=null;
   const hidden=typeof document!=='undefined'&&document.visibilityState==='hidden';
   const row=host.selected();
   if(!row||!row.local||state.tab!=='profile'||state.editing)return;
   if(!hidden){await readRuns();await readMonitor();await reconcile();if(!part.setting&&!part.confirmTrading)host.redraw();await followOrders();}
   watch();
  },RUNS_MS);
 }
 /** A run the Terminal still calls for a strategy its owner (or an AI app) saved as stopped is stopped here. */
 async function reconcile(){
  if(!hasRuns)return;
  for(const row of state.rows.filter(item=>item.local)){
   for(const item of row.strategies){
    const run=runOf(row,item);
    if(run&&run.status!=='stopped'&&item.run!=='running'){try{await bridge.stopRun({id:run.id});}catch{}}
   }
  }
 }

 /** Save one strategy's settings (and only them) to Local Trader; the list shows its answer. */
 const saveSettings=(row,item,settings)=>host.save(row,{revision:row.revision,
  strategies:row.strategies.map(each=>each.key===item.key?{key:each.key,settings}:{key:each.key})});
 /** Save whether one strategy runs, on the Trader as this page has it now: Start and Stop each save the Trader, so a second
  * click made while the first is being prepared or saved holds an old copy, which Local Trader refuses with nothing saved
  * (T1 walk, 2026-12-23). One refused so is sent again on the Trader read since, at most twice; one with no answer never
  * is. A Start goes on only while what it runs is as it was at the click (startsAs). */
 async function saveRun(row,item,run){
  for(let again=2;;again--){
   const now=state.rows.find(each=>each.id===row.id)||row,kept=now.strategies.find(each=>each.key===item.key);
   if(run==='running'&&!(kept&&startsAs(row,item,now,kept)))throw Error(words.changedMeanwhile);
   if(!kept)return now;
   try{return await saveSettings(now,kept,{run});}
   catch(error){if(!error?.old||!again)throw error;await error.read;}
  }
 }
 /** Only the switch: Local Trader takes trading off at any revision (local/store.py turns_off), and on only at this one. */
 const saveTrading=(row,on)=>host.save(row,{revision:row.revision,trading:{allow_execution:on}});
 async function sources(producer){
  if(part.sources.has(producer))return part.sources.get(producer);
  const value=await host.send('traders_strategy_sources',{producer},180000);
  const found={library:value.library||[],processors:value.processors||[],pools:value.pools||[],unread:value.unread||[]};
  part.sources.set(producer,found);return found;
 }
 async function template(producer,item){
  if(item.source!=='template')return {title:'',fields:[]};
  const key=producer+' '+item.strategyId;
  if(part.templates.has(key))return part.templates.get(key);
  const value=await host.send('traders_strategy_template',{producer,strategy_id:item.strategyId},120000);
  const found={title:value.title||'',fields:Array.isArray(value.fields)?value.fields:[]};
  part.templates.set(key,found);return found;
 }

 // --- Start and Stop --------------------------------------------------------------------------------------------------
 /** A Strategy Monitor strategy's definition, as the Monitor keeps it now for this Trader (the tab on this page). */
 async function monitorDefinition(row,item){
  const kept=typeof host.monitorStrategies==='function'?await host.monitorStrategies(row)
   :monitorKept(typeof bridge.parameters==='function'?(await bridge.parameters())?.values:null);
  const found=kept.find(entry=>entry.strategyId===item.strategyId);
  if(!found)throw Error(fill(words.monitorGone,shownName(item,words)));
  return found.definition;
 }
 async function start(row,item){
  const problem=startProblem(item,words);if(problem)throw Error(problem);
  if(!row.producer)throw Error(words.pickProducer);
  if(!hasRuns)throw Error(words.noRuns);
  const quotes=item.source==='template'?priceSource(host.context&&host.context()):'';
  const kept=item.source==='monitor'?await monitorDefinition(row,item):null;
  const prepared=await host.send('traders_strategy_prepare',{producer:row.producer,source:item.source||'producer',
   ...(item.source==='library'&&item.library?{library:{place:item.library.place,id:item.library.id,name:item.library.name||item.name}}:{strategy_id:item.strategyId}),
   ...(quotes?{price_source:quotes}:{}),...(kept?{definition:kept}:{}),
   instruments:item.instruments,...(item.parameters&&Object.keys(item.parameters).length?{parameters:item.parameters}:{})},240000);
  const next=await saveRun(row,item,'running');
  const fresh=next.strategies.find(each=>each.key===item.key)||item;
  const seconds=every(prepared.interval,prepared.definition&&prepared.definition.max_data_age_seconds);
  await bridge.schedule({compositionReference:host.reference,key:runKey(next,fresh),label:shownName(fresh,words).slice(0,100),
   everySeconds:seconds,keyField:'request_key',
   input:{operation:'traders_strategy_step',parameters:{trader:next.agentId,local:next.local,strategy:fresh.key,producer:next.producer,
    definition:prepared.definition,bindings:prepared.bindings,interval:prepared.interval,start:new Date().toISOString(),every:seconds,
    ...(kept?{settings_mark:settingsMark(kept)}:{})}},
   carry:{into:['parameters','carry'],from:['response','carry']}});
  await readRuns();
  return {started:fresh.label||fresh.name,every_minutes:Math.round(every(prepared.interval)/60)};
 }
 /** Stop: saved as stopped first, so the Terminal's next call does nothing even before its run is stopped. */
 async function stop(row,item,{terminal=true}={}){
  const next=item.run==='running'?await saveRun(row,item,'stopped'):row;
  if(terminal){const run=runOf(row,item);if(run&&run.status!=='stopped'){try{await bridge.stopRun({id:run.id});}catch{}}await readRuns();}
  return {stopped:item.label||item.name,trader:next.name};
 }
 /** "Stop and close", after the person's OK: stopped first (its exits rest meanwhile), then closed from its Order
  * Processors' own lists of its orders. */
 async function stopAndClose(row,item){
  const run=runOf(row,item),processors=closeProcessors(item,run);
  if(!processors.length)throw Error(words.noProcessorsToClose);
  await stop(row,item);
  const value=await host.send('traders_strategy_close',{trader:row.agentId,local:row.local,strategy:item.key,processors},240000);
  part.said.set(item.key,closedText(value,words));keepCloses(item,closesOf(value));
  return value;
 }
 async function runClose(row,item){
  const asked=part.confirmClose;asked.busy=true;asked.error='';host.redraw();
  try{await stopAndClose(row,item);part.confirmClose=null;}
  catch(error){asked.busy=false;asked.error=error?.message||String(error);}
  host.redraw();followOrders();
 }
 /** One click on a strategy: `what` is 'start' or 'stop', which its waiting line says until it is done. */
 async function act(row,item,what,run){
  if(part.busy.has(item.key))return;
  part.busy.set(item.key,what);part.busyAt.set(item.key,Date.now());part.note.delete(item.key);part.said.delete(item.key);part.lateStops.delete(item.key);
  part.cut.delete(item.key);if(what==='start')starting.set(item.key,Date.now());keepStarting();host.redraw();
  try{await run();}catch(error){part.note.set(item.key,error?.message||String(error));if(what==='stop'&&error?.settled)part.lateStops.add(item.key);}
  finally{part.busy.delete(item.key);if(starting.delete(item.key))keepStarting();host.redraw();followOrders();}
 }

 // --- drawing ---------------------------------------------------------------------------------------------------------
 function draw(into,row){
  const box=el('div','tl-group tl-strats'),waits=[];into.append(box);
  box.append(el('h4','tl-group-title',words.strategies));
  // The trading switch: off for a new Trader; turning it on takes a second click.
  const switchLine=el('div','tl-switch');box.append(switchLine);
  const on=row.trading&&row.trading.allow_execution===true;
  switchLine.append(el('span',on?'tl-on':'tl-muted',on?words.ordersOn:words.ordersOff));
  if(row.canEdit&&!part.confirmTrading)host.button(switchLine,on?'trading_off':'trading_on',on?words.turnOff:words.turnOn,()=>{
   part.tradingSaid=null;part.confirmTrading={id:row.id,on:!on};
   if(on)runTrading(row,false);else host.redraw();
  },!state.busy);
  if(part.confirmTrading&&part.confirmTrading.id===row.id){
   const asked=part.confirmTrading,ask=el('div','tl-confirm');box.append(ask);ask.setAttribute('role','alertdialog');
   if(asked.on)ask.append(el('p',undefined,words.tradingConfirm));
   if(asked.busy)waits.push(waitingLine(ask,words.saving,locale));
   if(asked.on){const actions=el('div','tl-actions');ask.append(actions);
    host.button(actions,'confirm_trading',words.turnOn,()=>runTrading(row,true),!asked.busy);
    host.button(actions,'keep_trading_off',words.cancel,()=>{part.confirmTrading=null;host.redraw();},!asked.busy);}
  }
  // Why the switch didn't take, beside the button the Trader's state calls for, never in its place; gone once the Trader
  // is as asked, which a save that went through late may be only minutes after (traders.mjs lookAgain).
  if(part.tradingSaid&&part.tradingSaid.id===row.id&&part.tradingSaid.wanted===on)part.tradingSaid=null;
  if(part.tradingSaid&&part.tradingSaid.id===row.id){
   const said=el('div','tl-confirm');box.append(said);said.setAttribute('role','alert');
   said.append(el('p','tl-error',part.tradingSaid.text));
   if(part.tradingSaid.since)waits.push(waitingLine(said,words.readingAgain,locale,part.tradingSaid.since));
  }
  if(!row.strategies.length){box.append(el('p','tl-muted',words.noStrategies));return waits;}
  if(part.runsError)box.append(el('p','tl-error',part.runsError));
  if(part.ordersWhy?.text&&part.ordersWhy.id===row.id&&workingOrders(row).length)box.append(el('p','tl-error',fill(words.ordersUnreadWhy,part.ordersWhy.text)));
  // An order this page has not asked about yet is read at once, so a stopped strategy's never shows only its run's word.
  if(!part.readOrders&&workingOrders(row).some(order=>!part.latest.has(order.order)))Promise.resolve().then(()=>followOrders(0));
  // Read as a Trader is opened, then with the runs every 30 s.
  if(row.local&&part.monitor?.row!==row.id&&!part.monitorReading&&comparable(row)){
   part.monitorReading=true;
   Promise.resolve().then(readMonitor).then(()=>{part.monitorReading=false;if(part.monitor?.row===row.id&&!part.setting)host.redraw();});
  }
  for(const item of row.strategies)drawOne(box,row,item,waits);
  return waits;
 }
 /** Turn trading on or off. When it fails, the question closes and the switch stays on the page, drawn from the Trader as
  * read again; a late save that went through after all needs no message. */
 async function runTrading(row,on){
  const asked=part.confirmTrading;asked.busy=true;host.redraw();
  const close=()=>{if(part.confirmTrading===asked)part.confirmTrading=null;};
  try{await saveTrading(row,on);close();}
  catch(error){
   const said=part.tradingSaid={id:row.id,wanted:on,text:error?.message||String(error),since:Date.now()};
   close();host.redraw();
   await error?.read;
   said.since=null;
  }
  host.redraw();followOrders();
 }
 function drawOne(box,row,item,waits){
  // A Stop answered late that went through after all needs no message; nor does a Start that was cut off once it runs.
  if(item.run!=='running'&&part.lateStops.delete(item.key))part.note.delete(item.key);
  const run=runOf(row,item),busy=part.busy.has(item.key),shown=whileStarting(item,run,part.busy.get(item.key)==='start');
  const stateNow=runState(shown,run),line=el('div','tl-strategy');box.append(line);
  const head=el('div','tl-strategy-head');line.append(head);
  const name=el('div','tl-strategy-name');head.append(name);
  name.append(el('b',undefined,shownName(item,words)));
  const market=item.poolName?fill(words.pool,item.poolName):(item.instruments||[]).join(', ')||words.noTickers;
  name.append(el('span','tl-muted',' · '+market));
  const tools=el('div','tl-actions');head.append(tools);
  const running=stateNow==='running'||stateNow==='paused'||stateNow==='notHere';
  const asking=part.confirmClose&&part.confirmClose.key===item.key&&part.confirmClose.row===row.id;
  if(row.canEdit){
   if(running)host.button(tools,'stop_'+item.key,words.stop,()=>act(row,item,'stop',()=>stop(row,item)),!busy);
   else host.button(tools,'start_'+item.key,words.start,()=>act(row,item,'start',()=>start(row,item)),!busy&&!startProblem(item,words));
   // T13: closing asks first; a stopped strategy that still holds offers it too.
   if(row.local&&(running||Object.keys(heldOf(run)).length))host.button(tools,'stop_close_'+item.key,running?words.stopClose:words.closePositions,
    ()=>{part.confirmClose={row:row.id,key:item.key};host.redraw();},!busy&&!asking);
   host.button(tools,'settings_'+item.key,words.settings,()=>openSettings(row,item),!busy&&!running&&!(part.setting&&part.setting.key===item.key));
  }
  const state=el('div','tl-run tl-run-'+stateNow);line.append(state);
  state.textContent=runText(shown,run,words,locale)+' · '+sourceText(item,words)
   +(item.size&&item.size.value?' · '+(item.size.mode==='quantity'?fill(words.sizeShares,item.size.value):fill(words.sizeCash,item.size.value)):'')
   +' · '+(item.orderType==='limit'?words.limitOrder:words.marketOrder)+' · '+(item.processor?item.processor.name:words.signalsOnly);
  const failed=failedText(item,run,words,locale);if(failed&&!busy)line.append(el('p','tl-error',failed));
  if(!busy&&changedSince(item,run,monitorOf(row)))line.append(el('p','tl-notice',words.settingsChanged));
  if(busy){const wait=el('p','tl-status');line.append(wait);waits.push(waitingLine(wait,part.busy.get(item.key)==='stop'?words.stopping:words.starting,locale,part.busyAt.get(item.key)));}
  if(asking){
   const asked=part.confirmClose,ask=el('div','tl-confirm');line.append(ask);ask.setAttribute('role','alertdialog');
   ask.append(el('p',undefined,fill(words.closeConfirm,shownName(item,words))));
   const status=el('p','tl-error');status.setAttribute('role','status');ask.append(status);
   if(asked.busy)waits.push(waitingLine(status,words.closingWait,locale));else{status.textContent=asked.error||'';status.hidden=!asked.error;}
   const actions=el('div','tl-actions');ask.append(actions);
   host.button(actions,'confirm_close_'+item.key,running?words.stopClose:words.closePositions,()=>runClose(row,item),!asked.busy);
   host.button(actions,'keep_open_'+item.key,words.cancel,()=>{part.confirmClose=null;host.redraw();},!asked.busy);
  }
  const problem=part.note.get(item.key)||(!running&&row.canEdit?startProblem(item,words):'');
  if(problem)line.append(el('p','tl-error',noteText(problem,words)));
  if(part.cut.has(item.key)&&part.runsAt){
   if(stateNow==='running'||stateNow==='paused')Promise.resolve().then(()=>forgetCut(item.key));
   else if(!busy&&row.canEdit)line.append(el('p','tl-error',fill(running?words.startCutStop:words.startCut,clock(part.cut.get(item.key),locale))));
  }
  if(part.said.has(item.key))line.append(el('p','tl-muted',part.said.get(item.key)));
  const signals=signalsOf(run,words);
  // list-detail: none, the latest step's signal for each ticker, a value inside the chosen strategy's detail
  if(signals.length){const list=el('ul','tl-signals');line.append(list);
   for(const signal of signals){const li=el('li');li.append(el('b',undefined,signal.ticker+' '),document.createTextNode(signal.text));list.append(li);}}
  const orders=ordersOf(run);
  // list-detail: none, the run's latest orders, values inside the chosen strategy's detail
  if(orders.length){const list=el('ul','tl-orders');line.append(list);
   for(const order of orders){const again=stateNow==='running'?askedAgain(order,run,words,locale):'',read=part.latest.get(order.order);
    const li=el('li',undefined,orderText(order,words)+(again?' · '+again:''));list.append(li);
    if(read&&read.reading)waits.push(waitingLine(li,words.readingOrder,locale,read.at));}}
  if(part.setting&&part.setting.key===item.key&&part.setting.row===row.id)drawSettings(line,row,item,waits);
 }
 function openSettings(row,item){
  const setting={key:item.key,row:row.id,draft:settingsDraft(item),loaded:null,error:''};part.setting=setting;host.redraw();
  Promise.all([sources(row.producer||''),template(row.producer||'',item)]).then(([found,declared])=>{
   if(part.setting!==setting)return;
   setting.loaded={...found,fields:declared.fields,title:declared.title};
   for(const field of declared.fields)if(setting.draft.parameters[field.key]===undefined&&field.value!==undefined&&field.value!==null)setting.draft.parameters[field.key]=field.value;
   host.redraw();
  },error=>{if(part.setting===setting){setting.error=error?.message||String(error);host.redraw();}});
 }
 function drawSettings(into,row,item,waits){
  const setting=part.setting,draft=setting.draft,form=el('div','tl-settings');into.append(form);
  if(setting.error&&!setting.loaded){form.append(el('p','tl-error',setting.error));host.button(form,'cancel_settings',words.cancel,()=>{part.setting=null;host.redraw();});return;}
  if(!setting.loaded){const wait=el('p','tl-status');form.append(wait);waits.push(waitingLine(wait,words.readingSettings,locale));return;}
  const {pools,processors,fields,unread}=setting.loaded,busy=draft.busy;
  const controls=[
   ...(pools.length?[{type:'comboBox',name:'target',text:words.tradesWhat,dropDownStyle:'dropDownList',enabled:!busy,
    items:[{value:'tickers',text:words.theseTickers},{value:'pool',text:words.aStockPool}],dataBindings:{selectedValue:{$param:'/target'}}}]:[]),
   ...(draft.target==='pool'?[{type:'comboBox',name:'pool',text:words.stockPool,dropDownStyle:'dropDownList',enabled:!busy,
    items:[{value:'',text:words.choosePool},...pools.map(pool=>({value:pool.name,text:pool.name+' ('+pool.symbols.length+')',group:pool.organization}))],
    dataBindings:{selectedValue:{$param:'/pool'}}}]
    :[{type:'label',name:'tickers_label',text:words.tickers},{type:'textBox',name:'tickers',placeholderText:'2330.TW, 2317.TW',maxLength:400,enabled:!busy,dataBindings:{text:{$param:'/tickers'}}}]),
   ...fields.map(field=>parameterControl(field,busy)),
   {type:'comboBox',name:'size_mode',text:words.size,dropDownStyle:'dropDownList',enabled:!busy,
    items:[{value:'cash',text:words.sizeByCash},{value:'quantity',text:words.sizeByShares}],dataBindings:{selectedValue:{$param:'/sizeMode'}}},
   {type:'textBox',name:'size_value',placeholderText:draft.sizeMode==='quantity'?words.shares:words.amount,maxLength:24,enabled:!busy,dataBindings:{text:{$param:'/sizeValue'}}},
   {type:'comboBox',name:'order_type',text:words.orderType,dropDownStyle:'dropDownList',enabled:!busy,
    items:[{value:'market',text:words.marketOrder},{value:'limit',text:words.limitOrder}],dataBindings:{selectedValue:{$param:'/orderType'}}},
   {type:'comboBox',name:'processor',text:words.venue,dropDownStyle:'dropDownList',enabled:!busy,
    items:processorItems(processors,words,draft.processor),dataBindings:{selectedValue:{$param:'/processor'}}}];
  const body=el('div','tl-group-body');form.append(body);
  if(setting.loaded.title)body.append(el('p','tl-muted',fill(words.templateNamed,setting.loaded.title)));
  const values={target:draft.target,pool:draft.pool,tickers:draft.tickers,sizeMode:draft.sizeMode,sizeValue:draft.sizeValue,orderType:draft.orderType,
   processor:draft.processor,...Object.fromEntries(fields.map(field=>['p_'+field.key,draft.parameters[field.key]??(field.type==='boolean'?false:'')]))};
  renderControls(body,controls,{values,onValues:next=>{
   let redraw=false;
   for(const key of ['pool','tickers','sizeValue','orderType','processor'])if(typeof next[key]==='string')draft[key]=next[key];
   if(next.target==='tickers'||next.target==='pool'){redraw=next.target!==draft.target;draft.target=next.target;}
   if(next.sizeMode==='cash'||next.sizeMode==='quantity'){redraw=redraw||next.sizeMode!==draft.sizeMode;draft.sizeMode=next.sizeMode;}
   for(const field of fields)if(('p_'+field.key) in next)draft.parameters[field.key]=next['p_'+field.key];
   if(redraw)host.redraw();
  }});
  for(const why of unread||[])form.append(el('p','tl-muted',fill(words.libraryUnread,why)));
  const status=el('p',draft.error?'tl-error':'tl-status');status.setAttribute('role','status');form.append(status);
  if(busy)waits.push(waitingLine(status,words.saving,locale));else{status.textContent=draft.error;status.hidden=!draft.error;}
  const actions=el('div','tl-actions');form.append(actions);
  host.button(actions,'save_settings',words.save,()=>saveForm(row,item,setting),!busy);
  host.button(actions,'cancel_settings',words.cancel,()=>{part.setting=null;host.redraw();},!busy);
 }
 function parameterControl(field,busy){
  const name='p_'+field.key,binding={$param:'/'+name},title=fieldTitle(field,words);
  if(field.type==='boolean')return {type:'checkBox',name,text:title,enabled:!busy,dataBindings:{checked:binding}};
  if(field.type==='choice')return {type:'comboBox',name,text:title,dropDownStyle:'dropDownList',enabled:!busy,
   items:field.choices.map(value=>({value:String(value),text:String(value)})),dataBindings:{selectedValue:binding}};
  if(field.type==='number'||field.type==='integer')return {type:'numericUpDown',name,text:title,enabled:!busy,
   ...(typeof field.minimum==='number'?{minimum:field.minimum}:{}),...(typeof field.maximum==='number'?{maximum:field.maximum}:{}),
   decimalPlaces:field.type==='integer'?0:4,increment:field.type==='integer'?1:0.1,dataBindings:{value:binding}};
  return {type:'textBox',name,text:title,placeholderText:title,maxLength:200,enabled:!busy,dataBindings:{text:binding}};
 }
 async function saveForm(row,item,setting){
  const draft=setting.draft,problem=settingsProblem(draft,words,setting.loaded.pools);
  if(problem){draft.error=problem;host.redraw();return;}
  draft.busy=true;draft.error='';host.redraw();
  try{await saveSettings(row,item,settingsOf(draft,setting.loaded));if(part.setting===setting)part.setting=null;}
  catch(error){draft.busy=false;draft.error=error?.message||String(error);}
  host.redraw();
 }

 // --- what an AI app may ask (D24: describe, add and edit settings, Stop; never Start) ----------------------------------
 const pickStrategy=(row,name)=>{
  const wanted=String(name||'').trim().toLowerCase();
  const found=row.strategies.find(item=>[item.label||'',item.name,ownName(item,words)].some(name=>name.toLowerCase()===wanted))
   ||row.strategies.find(item=>(item.label||item.name).toLowerCase().includes(wanted));
  if(!found)throw Error(fill(words.noStrategyNamed,name||''));
  return found;
 };
 const actions={
  describe:async row=>{
   if(!part.runsAt||Date.now()-part.runsAt>RUNS_MS)await readRuns();
   await readMonitor();
   await readOrders(row,Date.now()-RUNS_MS);
   return {trading:row.trading&&row.trading.allow_execution===true?words.ordersOn:words.ordersOff,
    strategies:row.strategies.map(item=>{const run=runOf(row,item);
     return describedStrategy(whileStarting(item,run,part.busy.get(item.key)==='start'),run,words,locale,monitorOf(row));})};
  },
  edit:async(row,input)=>{
   if(!row.local)throw Error(words.settingsLocalOnly);
   const item=pickStrategy(row,input.strategy);
   const running=runState(item,runOf(row,item));
   if(running==='running'||running==='paused'||running==='notHere')throw Error(words.stopFirst);
   const found=await sources(row.producer||''),declared=await template(row.producer||'',item);
   const draft=settingsDraft(item);
   if(typeof input.stock_pool==='string'&&input.stock_pool){draft.target='pool';draft.pool=input.stock_pool;}
   else if(Array.isArray(input.tickers)){draft.target='tickers';draft.tickers=input.tickers.join(', ');}
   for(const [key,value] of Object.entries(input.parameters||{})){
    if(!declared.fields.some(field=>field.key===key))throw Error(fill(words.noParameter,key));
    draft.parameters[key]=value;
   }
   if(input.size_cash){draft.sizeMode='cash';draft.sizeValue=String(input.size_cash);}
   if(input.size_shares){draft.sizeMode='quantity';draft.sizeValue=String(input.size_shares);}
   if(ORDER_TYPES.includes(input.order_type))draft.orderType=input.order_type;
   if(typeof input.order_processor==='string'){
    const wanted=input.order_processor.trim().toLowerCase();
    const processor=wanted?found.processors.find(each=>each.name.toLowerCase()===wanted)||found.processors.find(each=>each.name.toLowerCase().includes(wanted)):null;
    if(wanted&&!processor)throw Error(fill(words.noProcessorNamed,input.order_processor));
    draft.processor=processor?processor.agentId:'';
   }
   const problem=settingsProblem(draft,words,found.pools);if(problem)throw Error(problem);
   const next=await saveSettings(row,item,settingsOf(draft,{...found,fields:declared.fields}));
   return {saved:item.label||item.name,trader:next.name};
  },
  stop:async(row,input)=>{
   const item=pickStrategy(row,input.strategy);
   const result=await stop(row,item,{terminal:false});
   // The Terminal's run is stopped once this action has answered: an AI app's action may not touch the runs itself.
   setTimeout(()=>{readRuns().then(reconcile).then(readRuns).then(()=>host.redraw()).catch(()=>{});},500);
   return result;
  },
 };
 readRuns().then(()=>{reconcile();host.redraw();});
 /** Whether a click or a form here is under way, which drawing the view again would cut off. */
 const busy=()=>!!(part.busy.size||part.setting||part.confirmTrading||part.confirmClose||part.readOrders||part.tradingSaid?.since);
 return {draw,busy,watch,actions,readRuns,runOf,sources,known:producer=>part.sources.get(producer)||null,
  stopTimer(){part.closed=true;if(part.timer){clearTimeout(part.timer);part.timer=null;}}};
}
