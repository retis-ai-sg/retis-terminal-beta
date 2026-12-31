/** Trader View's Positions and P&L tabs (release 0.3 T10): one Trader's book as the Portfolio's ledger records it.
 *
 * The ledger is the book of record (D25): the Trader's own count of cash and positions isn't shown, and where it
 * differs from the ledger a warning says so. Prices come from the quote source the viewer chose for quotes (one source
 * per schema; the Phema reference declares `market.quotes.v1`), read through the viewer's Terminal and passed to the
 * Portfolio's valuation, so no agent fetches them (list_view_book.py). Live quotes come only while the Positions tab is
 * shown and the source streams (D26: the release declares phemacast:live-rows); otherwise the tab is read again every
 * 60 s while it is shown, and never while it is hidden. Leaving the tab ends the stream (`traders_quiet`).
 *
 * Virtual (paper) and live results are separate books and never added together; a virtual one says so. Each book's
 * equity and drawdown are drawn with phemacast's chart kit, which the release puts before this view's script as one plain
 * script (phemacast/agent_view/chart_plain.py: `globalThis.phemacastChart`), since a Trader on this computer builds the
 * release with no bundler.
 *
 * Release 0.3 T13: the Positions tab also shows each bracket's resting exits (stop, target, trailing stop, time exit),
 * as the Order Processor keeps them, with Move and Cancel for the person's click. They change a working order, so they
 * are view code only and never AI actions; describe_positions only reads them. */
import {escapeHTML,waitingLine} from '../../../phemacast/agent_view/kit/list-detail.mjs';
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';
import {fill,shownName} from './words.mjs';

const QUOTES='market.quotes.v1';
/** A set of exits' parts, in the order the tab shows them. */
export const EXIT_ROLES=['stop_loss','take_profit','trailing_stop','time_exit'];
const PRICE=/^\d{1,15}(?:\.\d{1,8})?$/;
/** One exit's level as the tab writes it: a price, or for a time exit that it is set. */
export function exitLevel(exit,role,words,locale){
 if(role==='time_exit')return words.timeExitSet;
 const trail=exit.trail_percent?exit.trail_percent+'%':exit.trail_amount?money(exit.trail_amount,locale,4):'';
 return money(exit.level,locale,4)+(trail?' · '+fill(words.trails,trail):'')+(exit.moved?' · '+words.moved:'');
}
/** A set of exits in one line, as describe_positions tells an AI app. */
export function exitLine(set,words,locale){
 return EXIT_ROLES.filter(role=>set.exits[role]).map(role=>words['exit_'+role]+' '+exitLevel(set.exits[role],role,words,locale)).join(' · ');
}
/** The price a Move sends, checked: digits with at most eight decimals. */
export function movePrice(text,words){
 const value=String(text??'').trim().replace(/,/g,'');
 if(!PRICE.test(value)||!(Number(value)>0))throw Error(words.levelNeeded);
 return value;
}
const clickKey=()=>'ex'+Date.now().toString(36)+Math.random().toString(36).slice(2,12);
const EVERY_MS=60000,MOST_PROCESSORS=4;
export const PERIODS=['today','month','year','since_start'];

/** The source the viewer chose for each schema ({schema: agent id}), as the Terminal passes it. */
export function chosenSources(context){
 const out={};
 for(const [schema,row] of Object.entries(context&&context.dataSources||{}))if(row&&typeof row.agentId==='string')out[schema]=row.agentId;
 return out;
}
const number=value=>{const parsed=typeof value==='number'?value:typeof value==='string'&&value.trim()!==''?Number(value):NaN;return Number.isFinite(parsed)?parsed:null;};
/** A money or quantity value as the viewer's locale writes it; '—' when there is none. */
// Intl, never Number's toLocaleString: in the confined frame toLocaleString ignores the locale and groups no digits, so the
// 28410 walk (2026-12-11) showed 4050000 where the rest of the Terminal shows 4,050,000. Intl answers from the browser
// (phemacast/agent_view/confined/environment.js), as the kit's table does.
function formatted(value,locale,options){
 try{return new Intl.NumberFormat(locale||undefined,options).format(value);}catch{return new Intl.NumberFormat('en',options).format(value);}
}
/** A date or time as the viewer's locale writes it, through Intl for the same reason. */
export function dateText(at,locale,options){
 const day=new Date(at);
 try{return new Intl.DateTimeFormat(locale||undefined,options).format(day);}catch{return new Intl.DateTimeFormat('en',options).format(day);}
}
export function money(value,locale,digits=2){
 const parsed=number(value);if(parsed===null)return '—';
 return formatted(parsed,locale,{minimumFractionDigits:0,maximumFractionDigits:digits});
}
export function signedMoney(value,locale){const parsed=number(value);if(parsed===null)return '—';return (parsed>0?'+':'')+money(parsed,locale);}
export function percent(value,locale){const parsed=number(value);if(parsed===null)return '—';
 const shown=Math.round(parsed*1000)/10;return formatted(shown||0,locale,{maximumFractionDigits:1})+'%';}
const tone=value=>{const parsed=number(value);return parsed===null||parsed===0?'':parsed>0?'tl-up':'tl-down';};
/** A book's heading: its mode and currency; a virtual book says "virtual". */
export function bookTitle(book,words){return (book.mode==='virtual'?words.virtual:words.live)+' · '+book.currency;}
/** The strategy behind a Portfolio strategy id: a Local Trader's names its key there (list_view_strategies.strategy_id). */
export function strategyName(row,id,words){
 if(!id)return words.noStrategy;
 const match=/^lt:([a-f0-9]{24})\.([a-f0-9]{24})$/.exec(id);
 const found=match&&row.local===match[1]?row.strategies.find(item=>item.key===match[2]):null;
 if(found)return shownName(found,words);
 if(!match||row.local!==match[1])return words.otherStrategy;
 // This Trader's own, taken off it since: Local Trader keeps the names of those it saw go.
 const gone=(row.removed||[]).find(item=>item.key===match[2]);
 return gone?fill(words.removedStrategy,gone.name):words.goneStrategy;
}
/** The Order Processors a Trader's strategies send to, for their resting orders. */
export function processorsOf(row){
 return [...new Set(row.strategies.map(item=>item.processor&&item.processor.agentId).filter(Boolean))].slice(0,MOST_PROCESSORS);
}
/** Why no Order Processor could be asked for a Trader's orders, or '' when one was, or when looking for them failed
 * (`ordersWhy` says so). `value.processors`: the ones the answer asked; a Trader on Plaza asks only its strategies'. */
export function noProcessorText(row,value,words){
 if(processorsOf(row).length||value?.processors?.length||value?.ordersWhy?.length)return '';
 return row.local?words.noProcessorsFound:words.noProcessors;
}
/** How many units one contract of an option holds, from the ledger's own value of it: the answer doesn't name it. 1 for
 * anything else, and for a position the ledger had no price for. */
export function contractSize(position){
 const price=number(position.last_price),quantity=number(position.quantity),value=number(position.market_value);
 return price&&quantity&&value!==null?Number((value/(price*quantity)).toPrecision(12)):1;
}
/** A position at a newer price from the live stream: its value and unrealized P&L follow. */
export function repriced(position,last){
 const price=number(last),size=contractSize(position),quantity=number(position.quantity),cost=number(position.average_cost);
 if(price===null||quantity===null)return position;
 const value=price*quantity*size;
 return {...position,last_price:String(price),market_value:String(value),...(cost!==null?{unrealized_pnl:String(value-cost*quantity*size)}:{}),live:true};
}
/** Where the Trader's own count differs from the ledger (D25), or ''. */
export function mismatch(row,value,words){
 const own=row.state||{},books=value&&value.book&&Array.isArray(value.book.books)?value.book.books:[];
 const open=books.reduce((sum,book)=>sum+book.positions.filter(p=>number(p.quantity)).length,0);
 if(own.positions&&own.positions!==open)return fill(words.countDiffers,own.positions,open);
 return '';
}
/** What describe_positions and describe_pnl tell an AI app. */
/** A book that isn't shown, as an AI app reads it: why, in the viewer's words. */
function unshown(row,value,words){
 const status=value?value.status:'not_read';
 const note=status==='refused'?refusedNote(value,words):{no_book:words.noBook,not_member:words.notMember,unread:words.bookUnread}[status]||'';
 return {trader:row.name,status,note,reasons:value&&value.reasons||[]};
}
/** A book read refused without a reason (list_view_book.refused_read): the organizations the Trader is in, when the
 * book's own lists name them, so the tab never calls a refused read "not a member". */
export function refusedNote(value,words){
 const held=value&&Array.isArray(value.organizations)?value.organizations:[];
 return held.length?fill(words.bookRefusedMember,held.join(words.listJoin)):words.bookRefused;
}
export function describedPositions(row,value,words,locale){
 if(!value||value.status!=='ready')return unshown(row,value,words);
 return {trader:row.name,portfolio:value.portfolio,prices_from:value.source||'',live:value.live===true,
  books:value.book.books.map(book=>({book:bookTitle(book,words),cash:book.cash.balance,
   positions:book.positions.map(p=>({ticker:p.ticker,quantity:p.quantity,average_cost:p.average_cost,last_price:p.last_price,
    market_value:p.market_value,unrealized_pnl:p.unrealized_pnl,realized_pnl:p.realized_pnl,budget_share:percent(p.budget_share,locale)}))})),
  resting_orders:(value.orders||[]).map(order=>({ticker:order.ticker,side:order.side,quantity:order.quantity,type:order.type,price:order.price,
   strategy:strategyName(row,order.strategy,words)})),
  exits:(value.exits||[]).map(set=>({ticker:set.ticker,quantity:set.quantity,from:set.base,exits:exitLine(set,words,locale),
   strategy:strategyName(row,set.strategy,words)})),warning:mismatch(row,value,words)};
}
/** Why a book's unrealized P&L shows "—", or '': the 28410 walk (2026-12-11) blamed a missing period-start price on
 * "since start", which needs none, when an option and a bond had no price now. Open positions with no price now come
 * first, by ticker; else a period's starting price is missing. */
export function unknownNote(book,words){
 const unpriced=book.positions.filter(p=>number(p.quantity)&&(p.market_value===null||p.market_value===undefined||p.market_value===''))
  .map(p=>p.ticker);
 if(unpriced.length)return fill(words.noPriceNow,unpriced.slice(0,4).join(words.listJoin)+(unpriced.length>4?words.listJoin+'…':''));
 return PERIODS.some(period=>book.periods[period].unrealized===null)?words.noMark:'';
}
const MOST_POINTS=500;
/** A book's deepest fall from its peak at its fills, and its fall at the price now (null with no price now). The
 * Portfolio marks its equity at each fill and once now, so its own deepest shrinks again when a position that stood lower
 * than any fill is sold (T1 walk, 2026-12-22); the one at the fills never does. Of a ledger with more fills than the
 * curve holds, the Portfolio's own is the only one that counts them all (`all`). */
export function drawdowns(book,asOf){
 const points=Array.isArray(book.equity)?book.equity:[],last=points[points.length-1];
 const now=book.equity_complete&&last&&last.at===asOf?{value:last.drawdown,ratio:last.drawdown_ratio}:null;
 if(points.length>=MOST_POINTS)return {all:true,value:book.max_drawdown,ratio:book.max_drawdown_ratio,now};
 const lowest=key=>(now?points.slice(0,-1):points).map(point=>point[key]).filter(value=>number(value)!==null)
  .reduce((low,value)=>low===null||number(value)<number(low)?value:low,null);
 return {all:false,value:lowest('drawdown')??'0',ratio:lowest('drawdown_ratio'),now};
}
export function drawdownTitle(book,asOf,words,locale){
 const down=drawdowns(book,asOf),said=(text,item)=>fill(text,signedMoney(item.value,locale),percent(item.ratio,locale));
 return said(down.all?words.equityTitle:words.equityAtFills,down)+(down.now?' · '+said(words.equityNow,down.now):'');
}
export function describedPnl(row,value,words){
 if(!value||value.status!=='ready')return unshown(row,value,words);
 return {trader:row.name,books:value.book.books.map(book=>({book:bookTitle(book,words),
  periods:Object.fromEntries(PERIODS.map(period=>[words['period_'+period],{...book.periods[period]}])),
  ...(unknownNote(book,words)?{unknown:unknownNote(book,words)}:{}),
  strategies:book.strategies.map(item=>({strategy:strategyName(row,item.strategy_id,words),trades:item.trades,
   since_start:item.periods.since_start.total,today:item.periods.today.total})),
  drawdown:(({all,value:low,ratio,now})=>({[all?'deepest':'deepest_at_a_fill']:low,ratio,...(now?{now:now.value,now_ratio:now.ratio}:{})}))(drawdowns(book,value.book.as_of))}))};
}

const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=String(text);return node;};
/** One table row's cells; the columns named in `text` read left (a ticker, a side, a strategy), numbers right. */
const cells=(tag,values,text=[0])=>values.map((value,at)=>`<${tag}${text.includes(at)?' class="tl-t"':''}>${escapeHTML(value)}</${tag}>`).join('');

/** The two tabs and their reads. `host`: {state, words, locale, send, reference, context(), redraw, selected, onEvent}. */
export function bookPart(host){
 const {state,words,locale}=host;
 const part=state.book={by:new Map(),timer:null,streaming:false,sequence:null,charts:[],exit:null};
 const hidden=()=>typeof document!=='undefined'&&document.visibilityState==='hidden';
 const shown=()=>state.tab==='positions'||state.tab==='pnl';

 async function load(row){
  const id=row.id||row.agentId,entry=part.by.get(id)||{};
  if(entry.loading)return entry.loading;
  entry.error='';part.by.set(id,entry);
  entry.loading=(async()=>{
   try{
    const value=await host.send('traders_book',{trader:row.agentId,...(row.local?{local:row.local}:{}),
     offset:Math.max(-840,Math.min(840,-new Date().getTimezoneOffset())),sources:Object.fromEntries(Object.entries(chosenSources(host.context()))
      .filter(([schema])=>schema===QUOTES)),processors:processorsOf(row)},240000);
    entry.value=value;entry.at=Date.now();part.streaming=state.tab==='positions'&&value.live===true;
   }catch(error){entry.error=error?.message||String(error);}
   finally{entry.loading=null;if(shown())host.redraw();schedule();}
  })();
  Promise.resolve().then(()=>{if(shown())host.redraw();});
  return entry.loading;
 }
 /** Read again every 60 s while a tab is shown and no stream keeps the prices current. */
 function schedule(){
  if(part.timer){clearTimeout(part.timer);part.timer=null;}
  if(!shown()||(part.streaming&&state.tab==='positions'))return;
  part.timer=setTimeout(()=>{part.timer=null;const row=host.selected();if(row&&shown()&&!hidden())load(row);else schedule();},EVERY_MS);
 }
 /** The stream ends when the Positions tab is left: the Trader answers with no streams. */
 function quiet(){
  if(part.timer){clearTimeout(part.timer);part.timer=null;}
  if(!part.streaming)return;
  part.streaming=false;
  host.send('traders_quiet',{},30000).catch(()=>{});
 }
 function onLive(event){
  if(!event||event.operationId!==host.reference||event.sequence===part.sequence||state.tab!=='positions')return;
  part.sequence=event.sequence;
  const row=host.selected(),entry=row&&part.by.get(row.id||row.agentId);
  if(!entry||!entry.value||entry.value.status!=='ready')return;
  const latest={};
  for(const stream of Object.values(event.value?.streams||{}))
   for(const item of Array.isArray(stream?.rows)?stream.rows:[])if(item&&typeof item.ticker==='string')latest[item.ticker.toUpperCase()]=item.last;
  let changed=false;
  for(const book of entry.value.book.books)book.positions=book.positions.map(p=>{if(latest[p.ticker]===undefined)return p;changed=true;return repriced(p,latest[p.ticker]);});
  if(changed&&!part.redraw)part.redraw=setTimeout(()=>{part.redraw=null;if(state.tab==='positions')host.redraw();},250);
 }
 const off=typeof host.onEvent==='function'?host.onEvent(onLive):null;

 function head(node,row,entry,waits){
  const bar=el('div','tl-book-bar');node.append(bar);
  const value=entry&&entry.value;
  const said=value&&value.status==='ready'?[value.portfolio,value.source?fill(words.pricesFrom,value.source)+(value.live?' · '+words.liveQuotes:''):'']
   .filter(Boolean).join(' · '):'';
  bar.append(el('span','tl-muted',said));
  host.button(bar,'refresh_book',words.refresh,()=>load(row),!(entry&&entry.loading));
  if(!entry||entry.loading){const wait=el('p','tl-status');node.append(wait);waits.push(waitingLine(wait,words.readingBook,locale));}
  if(entry&&entry.error)node.append(el('p','tl-error',entry.error));
  if(!value)return null;
  if(value.status==='no_book'){node.append(el('p','tl-muted',words.noBook));return null;}
  if(value.status==='not_member'||value.status==='unread'||value.status==='refused'){
   node.append(value.status==='refused'?el('p','tl-warn',refusedNote(value,words))
    :el('p',value.status==='unread'?'tl-error':'tl-muted',value.status==='unread'?words.bookUnread:words.notMember));
   for(const why of value.reasons||[])node.append(el('p','tl-muted',why));return null;}
  if(value.quotesWhy)node.append(el('p','tl-warn',value.quotesWhy));
  const differs=mismatch(row,value,words);if(differs)node.append(el('p','tl-warn',differs));
  if(!value.book.books.length)node.append(el('p','tl-muted',words.noTrades));
  return value;
 }
 function drawPositions(node,row){
  const entry=part.by.get(row.id||row.agentId),waits=[];
  if(!entry)Promise.resolve().then(()=>load(row));
  const value=head(node,row,entry,waits);
  if(!value)return waits;
  for(const book of value.book.books){
   const box=el('div','tl-group tl-book');node.append(box);
   box.append(el('h4','tl-group-title',bookTitle(book,words)));
   const open=book.positions.filter(p=>number(p.quantity));
   if(open.length){
    // list-detail: none, a table of values (each open position's numbers) inside the chosen Trader's detail
    const table=el('table','tl-table');box.append(table);
    table.innerHTML='<thead><tr>'+cells('th',[words.ticker,words.quantity,words.averageCost,words.lastPrice,words.marketValue,words.unrealized,words.realized,words.budgetShare])+'</tr></thead><tbody>'
     +open.map(p=>`<tr${p.live?' class="tl-live"':''}><td>${escapeHTML(p.ticker)}</td><td>${escapeHTML(money(p.quantity,locale,4))}</td><td>${escapeHTML(money(p.average_cost,locale,4))}</td>` // list-detail: none, the rows of the table above
      +`<td>${escapeHTML(money(p.last_price,locale,4))}</td><td>${escapeHTML(money(p.market_value,locale))}</td>`
      +`<td class="${tone(p.unrealized_pnl)}">${escapeHTML(signedMoney(p.unrealized_pnl,locale))}</td><td class="${tone(p.realized_pnl)}">${escapeHTML(signedMoney(p.realized_pnl,locale))}</td>`
      +`<td>${escapeHTML(percent(p.budget_share,locale))}</td></tr>`).join('')+'</tbody>';
   }else box.append(el('p','tl-muted',words.noPositions));
   const cash=book.cash;
   box.append(el('p','tl-cash',[fill(words.cashLine,money(cash.balance,locale)),fill(words.cashStarting,money(cash.starting,locale)),
    fill(words.cashBought,money(cash.bought,locale)),fill(words.cashSold,money(cash.sold,locale)),fill(words.cashFees,money(cash.fees,locale))].join(' · ')));
  }
  drawExits(node,row,value,waits);
  const orders=value.orders||[];
  const resting=el('div','tl-group');node.append(resting);
  resting.append(el('h4','tl-group-title',words.restingOrders));
  if(orders.length){
   // list-detail: none, a table of values (each resting order's terms) inside the chosen Trader's detail
   const table=el('table','tl-table');resting.append(table);
   const text=[0,1,3,5];
   table.innerHTML='<thead><tr>'+cells('th',[words.ticker,words.side,words.quantity,words.orderType,words.price,words.strategy],text)+'</tr></thead><tbody>'
    +orders.map(order=>'<tr>'+cells('td',[order.ticker,order.side==='buy'?words.buy:words.sell,money(order.quantity,locale,4), // list-detail: none, the rows of the table above
     order.type==='limit'?words.limitShort:words.marketShort,order.price?money(order.price,locale,4):'—',strategyName(row,order.strategy,words)],text)+'</tr>').join('')+'</tbody>';
  }else if(noProcessorText(row,value,words)||!value.ordersWhy?.length)resting.append(el('p','tl-muted',noProcessorText(row,value,words)||words.noResting));
  for(const why of value.ordersWhy||[])resting.append(el('p','tl-muted',why));
  return waits;
 }
 /** Each bracket's resting exits (T13), with Move and Cancel for the person's click. */
 function drawExits(node,row,value,waits){
  const sets=value.exits||[];
  if(!sets.length)return;
  const box=el('div','tl-group tl-exits');node.append(box);
  box.append(el('h4','tl-group-title',words.exitsTitle));
  // list-detail: none, each position's resting exits, values inside the chosen Trader's detail
  for(const set of sets){
   const item=el('div','tl-exit-set');box.append(item);
   const head=el('div','tl-exit-head');item.append(head);
   head.append(el('b',undefined,set.ticker),el('span','tl-muted',' · '+fill(words.exitProtects,money(set.quantity,locale,4),money(set.base,locale,4))
    +' · '+strategyName(row,set.strategy,words)));
   for(const role of EXIT_ROLES){
    const exit=set.exits[role];if(!exit)continue;
    const line=el('div','tl-exit');item.append(line);
    line.append(el('span','tl-exit-role',words['exit_'+role]),el('span','tl-exit-level',exitLevel(exit,role,words,locale)));
    const editing=part.exit&&part.exit.order===set.order&&part.exit.group===set.group&&part.exit.role===role;
    if(!editing){
     const tools=el('span','tl-actions');line.append(tools);
     const busy=Boolean(part.exit&&part.exit.busy);
     if(role!=='time_exit')host.button(tools,'move_'+role+'_'+set.group,words.move,()=>{part.exit={order:set.order,group:set.group,role,move:true,price:exit.level||''};host.redraw();},!busy);
     host.button(tools,'cancel_'+role+'_'+set.group,words.cancelExit,()=>{part.exit={order:set.order,group:set.group,role,move:false};host.redraw();},!busy);
     continue;
    }
    const asked=part.exit,ask=el('div','tl-confirm tl-exit-edit');item.append(ask);ask.setAttribute('role','alertdialog');
    if(asked.move){
     const fields=el('div','tl-exit-fields');ask.append(fields);
     renderControls(fields,[{type:'label',name:'level_label',text:words.newLevel},
      {type:'textBox',name:'level',maxLength:24,enabled:!asked.busy,dataBindings:{text:{$param:'/level'}}}],
      {values:{level:asked.price},onValues:next=>{if('level' in next)asked.price=String(next.level??'');}});
    }else ask.append(el('p',undefined,fill(words.cancelExitConfirm,words['exit_'+role].toLowerCase(),set.ticker)));
    const status=el('p','tl-error');status.setAttribute('role','status');ask.append(status);
    if(asked.busy)waits.push(waitingLine(status,words.changingExit,locale));else{status.textContent=asked.error||'';status.hidden=!asked.error;}
    const actions=el('div','tl-actions');ask.append(actions);
    host.button(actions,'confirm_exit_'+role+'_'+set.group,asked.move?words.moveTo:words.cancelExit,()=>changeExit(row,set,role),!asked.busy);
    host.button(actions,'keep_exit_'+role+'_'+set.group,asked.move?words.back:words.keepExit,()=>{part.exit=null;host.redraw();},!asked.busy);
   }
  }
 }
 /** Move or Cancel one exit as the person asked, then read the book again. */
 async function changeExit(row,set,role){
  const asked=part.exit;
  try{
   const price=asked.move?movePrice(asked.price,words):null;
   asked.busy=true;asked.error='';host.redraw();
   await host.send('traders_exit_change',{trader:row.agentId,...(row.local?{local:row.local}:{}),processor:set.processor,order_id:set.order,
    role,action:asked.move?'move':'cancel',...(price?{price}:{}),group:set.group,request_key:clickKey()},120000);
   part.exit=null;
   await load(row);
  }catch(error){asked.busy=false;asked.error=error?.message||String(error);host.redraw();}
 }
 function drawPnl(node,row){
  const entry=part.by.get(row.id||row.agentId),waits=[];
  if(!entry)Promise.resolve().then(()=>load(row));
  const value=head(node,row,entry,waits);
  for(const chart of part.charts)try{chart.dispose();}catch{}
  part.charts=[];
  if(!value)return waits;
  for(const book of value.book.books){
   const box=el('div','tl-group tl-book');node.append(box);
   box.append(el('h4','tl-group-title',bookTitle(book,words)));
   // list-detail: none, a table of values (P&L by period) inside the chosen Trader's detail
   const table=el('table','tl-table');box.append(table);
   table.innerHTML='<thead><tr>'+cells('th',['',words.realized,words.unrealized,words.fees,words.total])+'</tr></thead><tbody>'
    +PERIODS.map(period=>{const p=book.periods[period]; // list-detail: none, the rows of the table above
     return `<tr><th>${escapeHTML(words['period_'+period])}</th><td class="${tone(p.realized)}">${escapeHTML(signedMoney(p.realized,locale))}</td>`
      +`<td class="${tone(p.unrealized)}">${escapeHTML(signedMoney(p.unrealized,locale))}</td><td>${escapeHTML(money(p.fees,locale))}</td>`
      +`<td class="${tone(p.total)}"><b>${escapeHTML(signedMoney(p.total,locale))}</b></td></tr>`;}).join('')+'</tbody>';
   const unknown=unknownNote(book,words);if(unknown)box.append(el('p','tl-muted',unknown));
   if(book.strategies.length){
    box.append(el('h4','tl-sub',words.byStrategy));
    // list-detail: none, a table of values (P&L by strategy) inside the chosen Trader's detail
    const by=el('table','tl-table');box.append(by);
    by.innerHTML='<thead><tr>'+cells('th',[words.strategy,words.trades,words['period_today'],words['period_month'],words['period_since_start']])+'</tr></thead><tbody>'
     +book.strategies.map(item=>`<tr><td>${escapeHTML(strategyName(row,item.strategy_id,words))}</td><td>${escapeHTML(String(item.trades))}</td>` // list-detail: none, the rows of the table above
      +['today','month','since_start'].map(period=>`<td class="${tone(item.periods[period].total)}">${escapeHTML(signedMoney(item.periods[period].total,locale))}</td>`).join('')+'</tr>').join('')+'</tbody>';
   }
   if(book.equity.length>1){
    box.append(el('h4','tl-sub',drawdownTitle(book,value.book.as_of,words,locale)));
    const holder=el('div','tl-chart');box.append(holder);
    const description={panels:[{id:'equity',height:'medium',series:[{dataset:'curve',x:'at',y:'equity',kind:'line',label:words.equity}]},
     {id:'drawdown',height:'short',series:[{dataset:'curve',x:'at',y:'drawdown',kind:'area',label:words.drawdown}]}],
     spacing:'time',zoom:false,drawing:false};
    const kit=globalThis.phemacastChart;
    try{if(!kit)throw Error(words.noChart);part.charts.push(kit.renderChart(holder,description,{curve:book.equity},{locale,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'}));}
    catch(error){holder.append(el('p','tl-error',error?.message||String(error)));}
    if(!book.equity_complete)box.append(el('p','tl-muted',words.equityPartial));
   }
  }
  return waits;
 }
 return {drawPositions,drawPnl,load,quiet,schedule,
  async describePositions(row){const entry=part.by.get(row.id||row.agentId);if(!entry||!entry.value||Date.now()-(entry.at||0)>EVERY_MS)await load(row);
   return describedPositions(row,part.by.get(row.id||row.agentId).value,words,locale);},
  async describePnl(row){const entry=part.by.get(row.id||row.agentId);if(!entry||!entry.value||Date.now()-(entry.at||0)>EVERY_MS)await load(row);
   return describedPnl(row,part.by.get(row.id||row.agentId).value,words);},
  forget(row){part.by.delete(row.id||row.agentId);},
  dispose(){quiet();for(const chart of part.charts)try{chart.dispose();}catch{}if(off)off();}};
}
