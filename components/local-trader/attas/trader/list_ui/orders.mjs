/** Trader View's Orders tab (release 0.3 T14, D43): each order a Trader sent, from the Order Processors its strategies
 * send to (list_view_algos.py): algo orders, and the plain ones (one order, or an entry with its exits).
 *
 * A table lists them, one line each: ticker, side, algo or order type, filled share, average price, and that price against
 * its arrival price and against the market's VWAP since it started, in basis points (above 0 is worse), as the Order
 * Processor works them out from the linked Venue. The chosen one's detail follows: its order and controls, its
 * progress, why it waits, and its children. The tab is read again every 15 s while it is shown and an order works.
 *
 * Pause, Resume, Change and Cancel are the person's clicks, drawn by view code and never AI actions: an AI app only
 * reads, through describe_algo_orders. A plain order has none of them: its strategy closes it. Each click carries its own key, so the Order Processor runs it once. */
import {escapeHTML,fieldsMarkup,waitingLine} from '../../../phemacast/agent_view/kit/list-detail.mjs';
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';
import {fill} from './words.mjs';
import {money,dateText,noProcessorText,processorsOf,strategyName} from './book.mjs';
import {noteText} from './strategies.mjs';

const EVERY_MS=15000,FRESH_MS=15000;
const PRICE=/^\d{1,15}(?:\.\d{1,8})?$/,CLOCK=/^([01]?\d|2[0-3]):([0-5]\d)$/;
export const ENDED=new Set(['filled','cancelled','rejected','expired','failed']);
const clickKey=()=>'ag'+Date.now().toString(36)+Math.random().toString(36).slice(2,12);
const number=value=>{const parsed=typeof value==='string'&&value.trim()!==''?Number(value):typeof value==='number'?value:NaN;return Number.isFinite(parsed)?parsed:null;};
const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=String(text);return node;};

/** Whether a parent still works (it may be paused). */
export function working(order){return order.state!=='ended'&&!ENDED.has(order.status);}
/** A filled share (0.4 → "40%"). */
export function shareText(value,locale){
 const parsed=number(value);if(parsed===null)return '—';
 return new Intl.NumberFormat(locale||undefined,{style:'percent',maximumFractionDigits:1}).format(parsed);
}
/** Basis points against a benchmark, signed; above 0 is worse. */
export function bpsText(value,words,locale){
 const parsed=number(value);if(parsed===null)return '—';
 return fill(words.bps,(parsed>0?'+':'')+new Intl.NumberFormat(locale||undefined,{maximumFractionDigits:1}).format(parsed));
}
// Above 0 is worse: marked as a warning, never in the rise and fall colours (which follow the market's convention).
const bpsTone=value=>{const parsed=number(value);return parsed!==null&&parsed>0?'tl-worse':'';};
/** A parent's state in the viewer's words: running, paused (and by whom), or ended (and how). */
export function stateText(order,words){
 if(order.state==='paused')return fill(words.algoPausedBy,words.pausedBy[order.paused_by]||words.pausedBy.person);
 if(order.state==='ended'||ENDED.has(order.status))return words.algoEnded[order.ended]||words.algoEnded[order.status]||words.algoState.ended;
 return words.algoState[order.state]||words.algoState.running;
}
/** A parent's state in a table cell: Working, Paused, or how it ended, in one or two words. */
export function shortState(order,words){
 if(order.state==='paused')return words.algoState.paused;
 if(order.state==='ended'||ENDED.has(order.status))return ['filled','cancelled','caller_cancelled','refused','rejected'].includes(order.ended||order.status)
  ?words.algoEnded[order.ended||order.status]:words.algoState.ended;
 return words.algoState[order.state]||words.algoState.running;
}
/** A control's value as the detail shows it. */
function controlText(key,value,words,locale){
 if(key==='start_at'||key==='end_at')return timeText(value,locale);
 if(key==='duration_seconds')return fill(words.minutes,Math.round(value/60));
 if(key==='interval_seconds')return fill(words.seconds,value);
 if(key==='participation'||key==='auction_share')return shareText(value,locale);
 if(key==='urgency')return words.urgencies[value]||value;
 if(key==='peg')return words.pegs[value]||value;
 if(key==='close_minutes')return fill(words.minutes,value);
 return typeof value==='number'?String(value):money(value,locale,8);
}
/** What an order goes out as: its algo, else a market or limit order. */
export const kindText=(order,words)=>order.algo?words.algoNames[order.algo]||order.name||order.algo:order.order_type==='limit'?words.limitShort:words.marketShort;
const timeText=(value,locale)=>{const at=number(value);return at===null?'—':dateText(at*1000,locale,{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});};
/** The detail's groups: the order, its progress and its state. */
export function detailGroups(order,words,locale){
 const p=order.progress||{},controls=order.controls||{};
 if(!order.algo)return [
  {label:words.algoOrder,fields:[{label:words.orderType,value:kindText(order,words)},{label:words.orderKind,value:words.plainKinds[order.kind]||words.plainKinds.single},
   {label:words.quantity,value:money(order.quantity,locale,8)},...(order.limit_price?[{label:words.price,value:money(order.limit_price,locale,8)}]:[]),
   {label:words.sentAt,value:timeText(order.created_at,locale)}]},
  {label:words.algoProgress,fields:[{label:words.filled,value:money(p.filled_quantity,locale,8)+' · '+shareText(p.filled_share,locale)},
   {label:words.averagePrice,value:money(p.average_price,locale,4)}]},
  {label:words.status,fields:[{label:words.state,value:stateText(order,words)},
   ...(order.reason?[{label:words.why,value:noteText(order.reason,words),wide:true}]:[])]}];
 return [
  {label:words.algoOrder,fields:[{label:words.algo,value:words.algoNames[order.algo]||order.name||order.algo},
   {label:words.quantity,value:money(order.quantity,locale,8)},
   {label:words.limitCap,value:order.limit_price?money(order.limit_price,locale,8):words.noLimit},
   ...Object.entries(controls).filter(([key])=>key!=='urgency').map(([key,value])=>({label:words.controls[key]||key,value:controlText(key,value,words,locale)})),
   ...(order.curve_points?[{label:words.controls.volume_curve,value:fill(words.points,order.curve_points)}]:[]),
   {label:words.urgency,value:words.urgencies[order.urgency]||order.urgency}]},
  {label:words.algoProgress,fields:[{label:words.filled,value:money(p.filled_quantity,locale,8)+' · '+shareText(p.filled_share,locale)},
   {label:words.averagePrice,value:money(p.average_price,locale,4)},
   {label:words.arrivalPrice,value:money(p.arrival_price,locale,4)},{label:words.vsArrival,value:bpsText(p.vs_arrival_bps,words,locale)},
   {label:words.marketVwap,value:money(p.market_vwap,locale,4)},{label:words.vsVwap,value:bpsText(p.vs_vwap_bps,words,locale)}]},
  {label:words.status,fields:[{label:words.state,value:stateText(order,words)},
   ...(order.reason?[{label:words.why,value:noteText(order.reason,words),wide:true}]:[])]}];
}
/** What describe_algo_orders tells an AI app: each order and its progress, and its latest children. */
export function describedAlgoOrders(row,value,words,locale,status='all'){
 if(!value)return {trader:row.name,orders:[],note:words.ordersUnread};
 const wanted=(value.orders||[]).filter(order=>status==='active'?working(order):status==='ended'?!working(order):true);
 return {trader:row.name,orders:wanted.map(order=>({ticker:order.symbol,side:order.side,...(order.algo?{algo:order.name||order.algo,urgency:order.urgency}
   :{order:kindText(order,words),...(order.kind==='bracket'?{with_exits:true}:{})}),quantity:order.quantity,limit_price:order.limit_price||null,state:stateText(order,words),
   ...(order.reason?{why:order.reason}:{}),strategy:strategyName(row,order.strategy,words),
   filled_share:shareText(order.progress?.filled_share,locale),average_price:order.progress?.average_price||null,
   arrival_price:order.progress?.arrival_price||null,vs_arrival_bps:order.progress?.vs_arrival_bps||null,
   market_vwap:order.progress?.market_vwap||null,vs_vwap_bps:order.progress?.vs_vwap_bps||null,
   children:order.children.length,latest_children:order.children.slice(-5).map(child=>({quantity:child.quantity,filled:child.filled_quantity,
    status:child.status,...(child.reason?{why:child.reason}:{})}))})),
  ...(value.ordersWhy?.length?{unread:value.ordersWhy}:{})};
}
/** The Change form's values as the Order Processor takes them; throws the reason a person reads. */
export function changesFrom(draft,order,words,now=new Date()){
 const changes={};
 const quantity=String(draft.quantity??'').trim().replace(/,/g,'');
 if(quantity&&quantity!==String(order.quantity)){if(!PRICE.test(quantity)||!(Number(quantity)>0))throw Error(words.quantityNeeded);changes.quantity=quantity;}
 const limit=String(draft.limit??'').trim().replace(/,/g,'');
 if(limit&&limit!==String(order.limit_price||'')){if(!order.limit_price)throw Error(words.noLimitToChange);
  if(!PRICE.test(limit)||!(Number(limit)>0))throw Error(words.levelNeeded);changes.limit_price=limit;}
 if(draft.urgency&&draft.urgency!==order.urgency)changes.urgency=draft.urgency;
 const end=String(draft.end??'').trim();
 if(end){const match=CLOCK.exec(end);if(!match)throw Error(words.endNeeded);
  const at=new Date(now);at.setHours(Number(match[1]),Number(match[2]),0,0);
  if(at<=now)throw Error(words.endPassed);changes.end_at=Math.round(at.getTime()/1000);}
 if(!Object.keys(changes).length)throw Error(words.nothingChanged);
 return changes;
}

/** The tab. `host`: {state, words, locale, send, redraw, selected, button}. */
export function ordersPart(host){
 const {state,words,locale}=host;
 const part=state.orders={by:new Map(),chosen:null,ask:null,timer:null};
 const hidden=()=>typeof document!=='undefined'&&document.visibilityState==='hidden';
 const shown=()=>state.tab==='orders';
 const idOf=row=>row.id||row.agentId;

 async function load(row){
  const id=idOf(row),entry=part.by.get(id)||{};
  if(entry.loading)return entry.loading;
  entry.error='';part.by.set(id,entry);
  const processors=processorsOf(row);
  // A Trader on this computer is asked about even with no strategy left: its orders stay where they were sent.
  if(!processors.length&&!row.local){entry.value={orders:[],ordersWhy:[],none:true};entry.at=Date.now();if(shown())host.redraw();return;}
  entry.loading=(async()=>{
   try{entry.value=await host.send('traders_algo_orders',{trader:row.agentId,...(row.local?{local:row.local}:{}),processors,status:'all'},120000);entry.at=Date.now();}
   catch(error){entry.error=error?.message||String(error);}
   finally{entry.loading=null;if(shown())host.redraw();schedule();}
  })();
  Promise.resolve().then(()=>{if(shown())host.redraw();});
  return entry.loading;
 }
 /** Read again every 15 s while the tab is shown and an order works. */
 function schedule(){
  if(part.timer){clearTimeout(part.timer);part.timer=null;}
  const row=host.selected(),entry=row&&part.by.get(idOf(row));
  if(!shown()||!entry?.value?.orders?.some(working))return;
  part.timer=setTimeout(()=>{part.timer=null;const now=host.selected();if(now&&shown()&&!hidden()&&!part.ask?.busy)load(now);else schedule();},EVERY_MS);
 }
 function quiet(){if(part.timer){clearTimeout(part.timer);part.timer=null;}}

 function draw(node,row){
  const entry=part.by.get(idOf(row)),waits=[];
  if(!entry)Promise.resolve().then(()=>load(row));
  const value=entry&&entry.value,orders=value?.orders||[];
  const bar=el('div','tl-book-bar');node.append(bar);
  const active=orders.filter(working).length;
  bar.append(el('span','tl-muted',value&&!value.none&&orders.length?fill(words.ordersCount,active,orders.length-active):''));
  host.button(bar,'refresh_orders',words.refresh,()=>load(row),!(entry&&entry.loading));
  if(!entry||entry.loading){const wait=el('p','tl-status');node.append(wait);waits.push(waitingLine(wait,words.readingOrders,locale));}
  if(entry?.error)node.append(el('p','tl-error',entry.error));
  if(!value)return waits;
  for(const why of value.ordersWhy||[])node.append(el('p','tl-muted',why));
  if(!orders.length){const none=noProcessorText(row,value,words);if(none||!value.ordersWhy?.length)node.append(el('p','tl-muted',none||words.noOrdersYet));return waits;}
  if(!orders.some(order=>order.order_id===part.chosen))part.chosen=(orders.find(working)||orders[0]).order_id;
  // The table scrolls sideways in its own box, so a narrow window never shifts the pane. The chosen row's detail
  // follows the table.
  const box=el('div','tl-group tl-algos'),scroll=el('div','tl-scroll');node.append(box);box.append(scroll);
  // list-detail: none, a table of values (each algo order's progress) inside the chosen Trader's detail
  const table=el('table','tl-table tl-algo-table');scroll.append(table);
  table.setAttribute('role','grid');table.setAttribute('aria-label',words.tabOrders);
  // Only an algo is measured against a benchmark: with none listed, those columns go.
  const measured=orders.some(order=>order.algo);
  table.innerHTML='<thead><tr>'+[words.ticker,words.algoOrder,words.state,words.filled,...(measured?[words.vsArrival,words.vsVwap]:[]),words.averagePrice]
   .map((text,at)=>`<th${at<3?' class="tl-t"':''}>${escapeHTML(text)}</th>`).join('')+'</tr></thead>';
  const body=el('tbody');table.append(body);
  // list-detail: none, the rows of the table above
  for(const order of orders){
   const p=order.progress||{},line=el('tr',order.order_id===part.chosen?'tl-chosen':'');body.append(line);
   line.tabIndex=order.order_id===part.chosen?0:-1;line.setAttribute('aria-selected',String(order.order_id===part.chosen));
   line.innerHTML=`<td class="tl-t">${escapeHTML(order.symbol)}</td>` // list-detail: none, the rows of the table above
    +`<td class="tl-t">${escapeHTML((order.side==='buy'?words.buy:words.sell)+' '+kindText(order,words))}</td>`
    +`<td class="tl-t${order.state==='paused'?' tl-worse':''}">${escapeHTML(shortState(order,words))}</td><td>${escapeHTML(shareText(p.filled_share,locale))}</td>`
    +(measured?`<td class="${bpsTone(p.vs_arrival_bps)}">${escapeHTML(bpsText(p.vs_arrival_bps,words,locale))}</td>`
    +`<td class="${bpsTone(p.vs_vwap_bps)}">${escapeHTML(bpsText(p.vs_vwap_bps,words,locale))}</td>`:'')+`<td>${escapeHTML(money(p.average_price,locale,4))}</td>`;
   line.addEventListener('click',()=>choose(order.order_id));
   line.addEventListener('keydown',event=>{
    const at=orders.indexOf(order),next=event.key==='ArrowDown'?orders[at+1]:event.key==='ArrowUp'?orders[at-1]:null;
    if(next){event.preventDefault();choose(next.order_id,true);}
   });
  }
  const order=orders.find(item=>item.order_id===part.chosen);
  drawChosen(node,row,order,waits);
  return waits;
 }
 function choose(orderId,focus=false){
  if(part.ask?.busy)return;
  part.chosen=orderId;part.ask=null;host.redraw();
  if(focus)Promise.resolve().then(()=>document.querySelector('.tl-algo-table tr.tl-chosen')?.focus());
 }
 function drawChosen(node,row,order,waits){
  const box=el('div','tl-group tl-algo-detail');node.append(box);
  const head=el('div','tl-exit-head');box.append(head);
  head.append(el('b',undefined,`${kindText(order,words)} · ${order.symbol} ${order.side==='buy'?words.buy:words.sell} ${money(order.quantity,locale,8)}`),
   el('span','tl-muted',' · '+strategyName(row,order.strategy,words)));
  const fields=el('div');fields.innerHTML=fieldsMarkup(detailGroups(order,words,locale),{locale});box.append(fields);
  if(order.algo&&working(order))drawActions(box,row,order,waits);
  const children=order.children||[];
  if(!order.algo&&!children.length)return;
  box.append(el('h4','tl-sub',fill(words.childrenTitle,children.length)));
  if(!children.length){box.append(el('p','tl-muted',words.noChildren));return;}
  // list-detail: none, a table of values (the chosen algo order's children) inside its detail
  const holder=el('div','tl-scroll'),table=el('table','tl-table tl-children');box.append(holder);holder.append(table);
  table.innerHTML='<thead><tr>'+[words.role,words.quantity,words.filled,words.averagePrice,words.price,words.state,words.why]
   .map((text,at)=>`<th${at===0||at>=5?' class="tl-t"':''}>${escapeHTML(text)}</th>`).join('')+'</tr></thead><tbody>'
   +(order.algo?children.slice().reverse():children).slice(0,50).map(child=>`<tr><td class="tl-t">${escapeHTML(words.childRoles[child.role]||words['exit_'+child.role]||child.role||'')}</td>` // list-detail: none, the rows of the table above
    +`<td>${escapeHTML(money(child.quantity,locale,8))}</td><td>${escapeHTML(money(child.filled_quantity,locale,8))}</td>`
    +`<td>${escapeHTML(money(child.average_price,locale,4))}</td>`
    +`<td>${escapeHTML(child.limit_price?money(child.limit_price,locale,4):child.time_in_force==='at_open'||child.time_in_force==='at_close'?words.inCall:words.marketShort)}</td>`
    +`<td class="tl-t">${escapeHTML(words.childStatus[child.status]||child.status||'')}</td>`
    +`<td class="tl-t tl-why" title="${escapeHTML(noteText(child.reason||'',words))}">${escapeHTML(noteText(child.reason||'',words))}</td></tr>`).join('')+'</tbody>';
  if(children.length>50)box.append(el('p','tl-muted',fill(words.childrenShown,50,children.length)));
 }
 /** Pause or Resume, Change and Cancel: the person's clicks only. Cancel and Change ask first. */
 function drawActions(box,row,order,waits){
  const asked=part.ask&&part.ask.order===order.order_id?part.ask:null;
  const tools=el('div','tl-actions tl-algo-actions');box.append(tools);
  if(!asked){
   const paused=order.state==='paused';
   host.button(tools,paused?'resume_algo':'pause_algo',paused?words.resume:words.pause,()=>send(row,order,paused?'resume':'pause'));
   host.button(tools,'change_algo',words.change,()=>{part.ask={order:order.order_id,action:'change',
    values:{quantity:order.quantity,limit:order.limit_price||'',urgency:order.urgency,end:''}};host.redraw();});
   host.button(tools,'cancel_algo',words.cancelOrder,()=>{part.ask={order:order.order_id,action:'cancel'};host.redraw();});
   return;
  }
  const ask=el('div','tl-confirm tl-algo-ask');ask.setAttribute('role','alertdialog');box.append(ask);
  if(asked.action==='change'){
   const fields=el('div','tl-algo-fields');ask.append(fields);
   renderControls(fields,[
    {type:'label',name:'quantity_label',text:words.quantity},{type:'textBox',name:'quantity',maxLength:24,enabled:!asked.busy,dataBindings:{text:{$param:'/quantity'}}},
    ...(order.limit_price?[{type:'label',name:'limit_label',text:words.limitCap},{type:'textBox',name:'limit',maxLength:24,enabled:!asked.busy,dataBindings:{text:{$param:'/limit'}}}]:[]),
    {type:'label',name:'urgency_label',text:words.urgency},{type:'comboBox',name:'urgency',dropDownStyle:'dropDownList',enabled:!asked.busy,
     items:['low','normal','high'].map(value=>({value,text:words.urgencies[value]})),dataBindings:{selectedValue:{$param:'/urgency'}}},
    {type:'label',name:'end_label',text:words.endAt},{type:'textBox',name:'end',maxLength:5,placeholderText:'13:20',enabled:!asked.busy,dataBindings:{text:{$param:'/end'}}}],
    {values:asked.values,onValues:next=>{Object.assign(asked.values,next);}});
  }else if(asked.action==='cancel')ask.append(el('p',undefined,fill(words.cancelAlgoConfirm,words.algoNames[order.algo]||order.name,order.symbol)));
  const status=el('p','tl-error');status.setAttribute('role','status');ask.append(status);
  if(asked.busy)waits.push(waitingLine(status,words.sendingCommand,locale));else{status.textContent=asked.error||'';status.hidden=!asked.error;}
  const actions=el('div','tl-actions');ask.append(actions);
  if(asked.action==='change')host.button(actions,'confirm_change_algo',words.sendChange,()=>send(row,order,'change'),!asked.busy);
  else if(asked.action==='cancel')host.button(actions,'confirm_cancel_algo',words.cancelOrder,()=>send(row,order,'cancel'),!asked.busy);
  host.button(actions,'keep_algo',words.back,()=>{part.ask=null;host.redraw();},!asked.busy);
 }
 /** One click sent to the order's Order Processor, then the tab read again. */
 async function send(row,order,action){
  const asked=part.ask&&part.ask.order===order.order_id?part.ask:(part.ask={order:order.order_id,action,values:{}});
  asked.action=action;
  try{
   const changes=action==='change'?changesFrom(asked.values,order,words):null;
   asked.busy=true;asked.error='';host.redraw();
   await host.send('traders_algo_command',{trader:row.agentId,...(row.local?{local:row.local}:{}),processor:order.processor,
    order_id:order.order_id,action,...(changes?{changes}:{}),request_key:clickKey()},120000);
   part.ask=null;
   await load(row);
  }catch(error){asked.busy=false;asked.error=error?.message||String(error);host.redraw();}
 }
 return {draw,load,schedule,quiet,
  async describe(row,status){const entry=part.by.get(idOf(row));if(!entry||!entry.value||Date.now()-(entry.at||0)>FRESH_MS)await load(row);
   return describedAlgoOrders(row,part.by.get(idOf(row))?.value,words,locale,status);},
  forget(row){part.by.delete(idOf(row));},
  dispose(){quiet();}};
}
