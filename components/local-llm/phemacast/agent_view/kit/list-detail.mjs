/** List and detail for agent views (AGENTS.md "Lists are list and detail"; Alvin, 2026-11-27: "all list should be
 * item/detail in a two or 3 panels detail, filter and sortable, and the spliter should be movable").
 *
 * The list of items sits on the left with a filter box, sortable column headers (or a sort control) and keyboard
 * choice; the chosen item's detail is on the right; a secondary pane may sit beside it (a note beside an article) and
 * folds away. The bars between panes are dragged, or moved with Left and Right, and every pane keeps a minimum width.
 * A view too narrow for the panes stacks them, list then detail. The bars' places, the fold, the sort and the chosen
 * item are kept in the Terminal (the view's kept values, phemacastAgentView.kept), never in browser storage.
 *
 * Alvin, 2026-11-28, on the Asset Storage list: "the list should display 1 or 2 most important fields only and make it
 * single at most double rows. the detail panel should make every fields grouped and placed orderly, no json should be
 * displayed to user unless original format is necessary". So a row shows at most two fields, each on one line cut with
 * an ellipsis: the first, then the second beside it or under it; everything else is in the detail. The detail draws
 * its fields in groups (fieldsMarkup) and structured values as labelled fields (readableMarkup), never as JSON; a file's
 * original text shows only on request (drawContent).
 *
 * It runs in the Terminal's confined frame (phemacast/agent_view/confined) as well as in a plain page: markup goes in
 * with innerHTML, events come through addEventListener (click, input, change, keydown, pointer*), timers are setTimeout
 * only, and layout changes through element.style properties. It stays one file without imports, so a view that isn't
 * bundled can load it as a plain script (phemacast/agent_view/list_detail.py plain_script).
 */
export const BAR=6;
export const FOLDED=28;
// The widths a view stacks below: the smallest step that leaves room for every pane's minimum (container queries in
// list-detail.css, one per step).
export const STACK_STEPS=[480,560,640,720,800,960];
export const KEPT_PREFIX='list-detail.';

export const WORDS={
 en:{filter:'Filter',count:'{0} items',one:'1 item',some:'{0} of {1}',none:'Nothing matches.',empty:'Nothing here yet.',
  waiting:'Loading… {0} s',failed:'Could not load: {0}',resize:'Drag to resize, or use Left and Right',sortBy:'Sort by {0}',
  sort:'Sort',up:'{0} ↑',down:'{0} ↓',fold:'Hide',unfold:'Show',all:'All',show:'Show',missing:'No item named "{0}" is in the list.',
  original:'Original',fields:'Fields',foldGroup:'Hide {0}',unfoldGroup:'Show {0}',andMore:'and {0} more',yes:'Yes',no:'No',fieldCount:'{0} fields',unreadable:'This content cannot be shown as fields.'},
 'zh-Hant':{filter:'篩選',count:'{0} 項',one:'1 項',some:'{0} / {1} 項',none:'沒有符合的項目。',empty:'尚無項目。',
  waiting:'載入中… {0} 秒',failed:'無法載入：{0}',resize:'拖曳調整寬度，或用左右鍵',sortBy:'依「{0}」排序',
  sort:'排序',up:'{0} ↑',down:'{0} ↓',fold:'收起',unfold:'展開',all:'全部',show:'顯示',missing:'清單中沒有「{0}」。',
  original:'原始格式',fields:'欄位',foldGroup:'收起「{0}」',unfoldGroup:'展開「{0}」',andMore:'還有 {0} 項',yes:'是',no:'否',fieldCount:'{0} 個欄位',unreadable:'無法以欄位顯示這份內容。'}};

/** The kit's own words in the viewer's language (any Chinese locale reads Traditional Chinese), with the view's
 * overrides. Labels the view passes (columns, placeholders) are the view's own and already translated. */
export function words(locale='',overrides={}){return {...(/^zh/i.test(String(locale||''))?WORDS['zh-Hant']:WORDS.en),...(overrides||{})};}
export function format(text,...args){return String(text??'').replace(/\{(\d)\}/g,(_,n)=>String(args[Number(n)]??''));}
const CSS_ESCAPE=value=>String(value).replace(/["\\]/g,'\\$&');
export function escapeHTML(value){return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}

/** The most fields a row shows. */
export const ROW_FIELDS=2;
/** Columns as the kit uses them. A column is {key, label, value(row), text(row), sort: 'text'|'number'|'time'|false,
 * width (a grid track, for the second field beside the first), align: 'end', below: true (the second field on its own
 * line under the first), hidden: true (sortable from the sort control and searched, not drawn)}. A row draws only the
 * first two columns that aren't hidden, each on one line cut with an ellipsis; any further column is hidden, so it
 * still sorts from the sort control. The detail pane shows everything else. */
export function columnsOf(list){
 const given=Array.isArray(list)&&list.length?list:[{key:'name'}];
 let drawn=0;
 return given.map((column,index)=>{
  const key=String(column.key||('column'+index));
  const hidden=column.hidden===true||drawn>=ROW_FIELDS;if(!hidden)drawn+=1;
  return {key,label:String(column.label??''),value:typeof column.value==='function'?column.value:row=>row?.[key],
   text:typeof column.text==='function'?column.text:null,
   sort:column.sort===false?false:['number','time'].includes(column.sort)?column.sort:'text',
   width:String(column.width||'max-content'),align:column.align==='end'?'end':'',hidden,below:column.below===true};
 });
}
const shown=value=>value===null||value===undefined||value===''?'':Array.isArray(value)?value.join(', '):String(value);
export function cellText(column,row){return column.text?shown(column.text(row)):shown(column.value(row));}

function sortable(value,kind){
 if(value===null||value===undefined||value==='')return null;
 if(kind==='number'){const number=typeof value==='number'?value:Number(value);return Number.isFinite(number)?number:null;}
 // The kit reads the time itself, the same in the confined frame as in a page; other text the engine may still read.
 if(kind==='time'){const read=readTime(value);const time=read?read.at:typeof value==='string'?Date.parse(value):NaN;return Number.isFinite(time)?time:null;}
 return String(value).toLowerCase();
}
/** The rows' indices in sorted order: empty values last in both directions, ties in their given order. */
export function sortOrder(rows,column,descending=false){
 const keyed=rows.map((row,index)=>({index,value:column?sortable(column.value(row),column.sort):null}));
 if(!column||column.sort===false)return keyed.map(item=>item.index);
 keyed.sort((x,y)=>{
  const a=x.value,b=y.value;
  if(a===b)return x.index-y.index;if(a===null)return 1;if(b===null)return -1;
  const order=column.sort==='text'?String(a).localeCompare(String(b)):a<b?-1:a>b?1:0;
  return (descending?-order:order)||x.index-y.index;
 });
 return keyed.map(item=>item.index);
}
/** The indices whose search text holds every word of the filter, in the given order. */
export function filterOrder(rows,order,text,search){
 const wanted=String(text||'').toLowerCase().split(/\s+/).filter(Boolean);
 if(!wanted.length)return order.slice();
 return order.filter(index=>{const words=String(search(rows[index])||'').toLowerCase();return wanted.every(word=>words.includes(word));});
}

/** The shown indices under their group headings. `group(row)` gives {key, label, rank}: groups go in rank order (the
 * order they first appear when no rank is given), each keeping the order it was given, so the sort applies within
 * each. A folded group keeps its heading and its count but shows no rows. Answers {sections: [{key, label, count,
 * folded, indexes}], order: the indices shown, in the order drawn}. */
export function sectionsOf(rows,order,group,folds=new Set()){
 if(typeof group!=='function')return {sections:null,order:order.slice()};
 const byKey=new Map();
 order.forEach((index,at)=>{
  const given=group(rows[index])||{},key=String(given.key??given.label??'');
  if(!byKey.has(key))byKey.set(key,{key,label:String(given.label??key),rank:Number.isFinite(given.rank)?given.rank:Infinity,first:at,indexes:[]});
  byKey.get(key).indexes.push(index);
 });
 const sections=[...byKey.values()].sort((a,b)=>a.rank===b.rank?a.first-b.first:a.rank<b.rank?-1:1)
  .map(({key,label,indexes})=>({key,label,count:indexes.length,folded:folds.has(key),indexes}));
 return {sections,order:sections.flatMap(section=>section.folded?[]:section.indexes)};
}

/** The smallest stacking step that leaves room for the panes' minimum widths and the bars. */
export function stackAt({minList=180,minDetail=240,minSecondary=200,panes=2}={}){
 const needed=minList+BAR+minDetail+(panes===3?BAR+minSecondary:0)+40;
 return STACK_STEPS.find(step=>step>=needed)||STACK_STEPS[STACK_STEPS.length-1];
}
/** The grid's columns: the list at its kept width (it gives way down to its minimum when the view is short of room),
 * the bar, the detail taking what is left above its minimum, then the secondary pane's bar and pane, or its fold. */
export function gridTemplate({list=null,secondary=null,folded=false,minList=180,minDetail=240,minSecondary=200,panes=2,listShare=0.34}={}){
 const share=Number(listShare)>0&&Number(listShare)<1?Math.round(Number(listShare)*100):34;
 const listTrack=list?`minmax(${minList}px,${Math.max(minList,Math.round(list))}px)`:`minmax(${minList}px,${share}%)`;
 let template=`${listTrack} ${BAR}px minmax(${minDetail}px,1fr)`;
 if(panes===3)template+=folded?` ${FOLDED}px`:` ${BAR}px `+(secondary?`minmax(${minSecondary}px,${Math.max(minSecondary,Math.round(secondary))}px)`:`minmax(${minSecondary}px,28%)`);
 return template;
}
/** A dragged width held between its minimum and what the other panes' minimums leave. */
export function clampWidth(width,{total=0,minimum=180,others=0}={}){
 const most=total>0?total-others:Infinity;
 return Math.round(Math.max(minimum,Math.min(Number(width)||minimum,most)));
}

/** A waiting line that counts its seconds (AGENTS.md: every query shows its waiting seconds where its answer goes).
 * Returns {node, stop()}; stop() takes the line away. */
// `since` (a time in ms) counts from an earlier start: a wait drawn again, on a page drawn again, keeps its seconds.
export function waitingLine(node,label,locale='',since=Date.now()){
 const line=document.createElement('p');line.className='ld-wait';line.setAttribute('role','status');node.append(line);
 const started=since,text=label||words(locale).waiting;let timer=null,stopped=false;
 // Each tick lands just after a whole second, so a timer that fires a little early never shows the same second twice.
 const tick=()=>{if(stopped)return;const elapsed=Date.now()-started;line.textContent=format(text,Math.floor(elapsed/1000));timer=setTimeout(tick,1000-elapsed%1000+25);};
 tick();
 return {node:line,stop(){if(stopped)return;stopped=true;clearTimeout(timer);line.remove();}};
}

// --- times: in the viewer's time zone and the Terminal's display format ---------------------------------------------------
// Alvin, 2026-11-29: "the time displayed are UTC? make sure it display system timezone". In the confined frame Date may
// not know the system's time zone and its toLocaleString ignores the locale, and neither knows the zone the Terminal
// shows times in. So the kit reads no Date's local fields: Intl answers from the browser (confined/environment.js), in
// the zone the view names (the timezone option), else the Terminal's display zone
// (phemacastAgentView.context.timezone), else the system's. Dates and clocks follow the Terminal's display format
// (the format option, else context.format: compact or full dates, a 24- or 12-hour clock) by the rules of the shared
// Phema formatter, phemacast/web/value-format.js. The kit stays one file without imports, so it carries its own copy of
// those rules; phemacast/tests/agent-view-list-detail.test.mjs holds the two to the same text.
// - Text that names its offset (Z, +08:00) is that instant, shown in the zone. Text without one is read as written:
//   re-reading it as local time would shift it a second time. A date alone is that calendar day, the same everywhere.
// - A number is a time only where the view says so (a field's kind): seconds, or milliseconds from 1e12 on.
const STAMP=/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?(?:\s*(Z|[+-]\d{2}(?::?\d{2})?))?$/i;
const CALENDAR_DAY=/^(\d{4})-(\d{2})-(\d{2})$/;
const TIME_KINDS=['datetime','date','time'];
/** A time the kit can read, else null: {at: its milliseconds, zoned: an instant to show in the viewer's zone, day: a
 * calendar date alone, date: the written date's midnight UTC (text only)}. Text must be a whole ISO date or stamp; a
 * number is seconds, or milliseconds from 1e12 on. */
function readTime(value){
 if(typeof value==='number')return Number.isFinite(value)?{at:Math.abs(value)<1e12?value*1000:value,zoned:true,day:false,date:null}:null;
 if(typeof value!=='string')return null;
 const text=value.trim(),day=CALENDAR_DAY.exec(text);
 // A month, day or clock out of range is no time (Date.UTC would carry it into the next one).
 const real=(y,mo,d,h=0,mi=0,s=0)=>mo>=1&&mo<=12&&d>=1&&d<=(Date.UTC(y,mo,1)-Date.UTC(y,mo-1,1))/86400000&&h<=23&&mi<=59&&s<=59;
 if(day){if(!real(+day[1],+day[2],+day[3]))return null;const at=Date.UTC(+day[1],day[2]-1,+day[3]);return {at,zoned:false,day:true,date:at};}
 const m=STAMP.exec(text);if(!m||!real(+m[1],+m[2],+m[3],+m[4],+m[5],+(m[6]||0)))return null;
 const fraction=m[7]?Math.floor(Number('0.'+m[7])*1000):0;
 let at=Date.UTC(+m[1],m[2]-1,+m[3],+m[4],+m[5],+(m[6]||0),fraction);
 const zone=m[8];
 if(zone&&!/^z$/i.test(zone)){const [,sign,hours,minutes]=/^([+-])(\d{2}):?(\d{2})?$/.exec(zone);at-=(sign==='-'?-1:1)*(Number(hours)*60+Number(minutes||0))*60000;}
 return Number.isFinite(at)?{at,zoned:!!zone,day:false,date:Date.UTC(+m[1],m[2]-1,+m[3])}:null;
}
const DISPLAY={dateTime:['compact','full'],clock:['24h','12h']};
const clocks=new Map();
const named=zone=>typeof zone==='string'&&zone&&zone!=='system'&&zone.length<=100?zone:'';
function knownZone(zone){
 // In the frame a wrong zone throws only when Intl is asked, so it is asked here.
 if(zone){try{return new Intl.DateTimeFormat('en',{timeZone:zone}).resolvedOptions().timeZone||zone;}catch{}}
 try{return Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';}catch{return 'UTC';}
}
/** The viewer's clock: {zone, text(value, kind)}. Options: locale, timezone (an IANA zone; the Terminal's display zone in
 * a view, else the system's) and format (the Terminal's display format, context.format). */
export function timeFormatter({locale='',timezone,format}={}){
 const context=globalThis.phemacastAgentView?.context||{};
 const given=format&&typeof format==='object'?format:context.format&&typeof context.format==='object'?context.format:{};
 const style={dateTime:DISPLAY.dateTime.includes(given.dateTime)?given.dateTime:'compact',clock:DISPLAY.clock.includes(given.clock)?given.clock:'24h'};
 const lang=/^zh/i.test(String(locale||''))?'zh-TW':String(locale||'')||'en',wanted=named(timezone)||named(context.timezone);
 const key=[lang,wanted,style.dateTime,style.clock].join('|');
 if(clocks.has(key))return clocks.get(key);
 if(clocks.size>=24)clocks.clear();
 const zone=knownZone(wanted),cache=new Map();
 const intl=options=>{const id=JSON.stringify(options);if(!cache.has(id)){let made;try{made=new Intl.DateTimeFormat(lang,options);made.resolvedOptions();}catch{made=new Intl.DateTimeFormat('en',options);}cache.set(id,made);}return cache.get(id);};
 const wall=(at,tz)=>Object.fromEntries(intl({timeZone:tz,calendar:'iso8601',numberingSystem:'latn',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
  .formatToParts(at).filter(part=>part.type!=='literal').map(part=>[part.type,part.value]));
 const clock=(seconds,tz)=>intl({timeZone:tz,hour:'2-digit',minute:'2-digit',...(seconds?{second:'2-digit'}:{}),...(style.clock==='12h'?{hour12:true}:{hourCycle:'h23'})});
 const full=style.dateTime==='full';
 const result={zone,format:style,
  /** The value as the viewer reads it, or null when it is no time the kit can read. kind: datetime (the default; a
   * date alone reads as its day), date or time. */
  text(value,kind='datetime'){
   const read=readTime(value);if(!read)return null;
   // A calendar date reads as written: a daily bar stamped at New York midnight is that day everywhere.
   const calendar=read.day||(kind==='date'&&read.date!==null),at=calendar?read.date:read.at;
   // Text without an offset keeps the clock it was written with; it is never moved into the zone.
   const tz=calendar||!read.zoned?'UTC':zone;
   if(kind==='time')return clock(full,tz).format(at);
   const p=wall(at,tz),midnight=p.hour==='00'&&p.minute==='00'&&p.second==='00';
   // Compact dates always carry the year, so dates from different panels read alike.
   const day=full?`${p.year}-${p.month}-${p.day}`:intl({timeZone:tz,year:'numeric',month:'numeric',day:'numeric'}).format(at);
   if(kind==='date'||calendar||(!full&&midnight))return day;
   return day+' '+clock(full,tz).format(at);
  }};
 clocks.set(key,result);
 return result;
}
/** A time as the viewer reads it (see timeFormatter); anything that is no time comes back as its text. */
export function timeText(value,{kind='datetime',...options}={}){
 if(value===null||value===undefined||value==='')return '';
 const text=timeFormatter(options).text(value,TIME_KINDS.includes(kind)?kind:'datetime');
 return text===null?String(value):text;
}

// --- the detail's fields: groups of labelled values, and structured values read as fields, never JSON --------------------
const OPAQUE=/^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{16,}|[A-Za-z0-9_-]{32,})$/i;
const ID_KEY=/^(?:id|uuid|_id|key)$|(?:_id|Id|ID|_uuid|Uuid|_key)$/;
const ACRONYMS={url:'URL',uri:'URI',id:'ID',api:'API',llm:'LLM',ai:'AI',csv:'CSV',json:'JSON',pdf:'PDF',html:'HTML',utc:'UTC'};
/** A key as people read it: published_at, publishedAt → Published at; url → URL. */
export function humanize(key){
 const text=String(key??'').replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_-]+/g,' ').trim().toLowerCase();
 const said=text.split(' ').map(word=>ACRONYMS[word]||word).join(' ');
 return said?said[0].toUpperCase()+said.slice(1):'';
}
/** Whether a value is an opaque identifier (a UUID, a hash, a token): such values are not shown (AGENTS.md: no UUIDs). */
export function opaque(value){return typeof value==='string'&&OPAQUE.test(value.trim());}
function scalarText(value,w,o){
 if(typeof value==='boolean')return value?w.yes:w.no;
 // A string that is a whole ISO date or stamp reads as a time; a number stays a number unless the field says it is one.
 if(typeof value==='string'&&readTime(value))return timeFormatter(o).text(value);
 return String(value);
}
// Text longer than this takes the detail's whole width rather than a narrow column.
const WIDE_TEXT=48;
const isScalar=value=>value===null||['string','number','boolean'].includes(typeof value);
const blank=value=>value===null||value===undefined||value===''||(Array.isArray(value)&&!value.length);
/**
 * A structured value (an object, a list, a scalar) as labelled fields, for the detail pane: an object becomes its fields
 * (labels from options.labels, else the key made readable), a list of words becomes chips, a list of records becomes
 * one card each (titled by its title or name), and text that is an ISO date or stamp reads as a time in the viewer's
 * zone and display format (timeFormatter: options locale, timezone and format). Identifiers (id, *_id, UUIDs, hashes) and
 * empty values are left out, a list shows its first `limit` items and says how many more, and nesting deeper than
 * `depth` says how many fields it holds. Never JSON. Returns markup.
 */
export function readableMarkup(value,options={},level=0){
 const o={limit:50,depth:6,locale:'',...options,labels:options.labels||{}},w=words(o.locale,o.words);
 if(blank(value))return '';
 if(isScalar(value))return escapeHTML(scalarText(value,w,o));
 if(Array.isArray(value)){
  const shownItems=value.slice(0,o.limit),rest=value.length-shownItems.length;
  const tail=rest>0?`<p class="ld-more-items">${escapeHTML(format(w.andMore,rest))}</p>`:'';
  if(value.every(isScalar))return `<span class="ld-chips">${shownItems.filter(item=>!blank(item)&&!opaque(item)).map(item=>`<span class="ld-chip">${escapeHTML(scalarText(item,w,o))}</span>`).join('')}</span>${rest>0?` <small class="ld-more-items">${escapeHTML(format(w.andMore,rest))}</small>`:''}`;
  if(level>=o.depth)return escapeHTML(format(w.andMore,value.length));
  return `<div class="ld-records">${shownItems.map(item=>{
   if(isScalar(item)||Array.isArray(item))return `<div class="ld-record">${readableMarkup(item,o,level+1)}</div>`;
   const titleKey=['title','name','label','headline'].find(key=>typeof item?.[key]==='string'&&item[key]);
   const rest={...item};if(titleKey)delete rest[titleKey];
   return `<div class="ld-record">${titleKey?`<strong class="ld-record-title">${escapeHTML(item[titleKey])}</strong>`:''}${readableMarkup(rest,o,level+1)}</div>`;
  }).join('')}</div>${tail}`;
 }
 if(typeof value==='object'){
  // An identifier field (id, *_id, key) and any opaque value are internal: they stay out.
  const entries=Object.entries(value).filter(([key,item])=>!blank(item)&&!opaque(item)&&!(ID_KEY.test(key)&&isScalar(item)&&typeof item!=='boolean'));
  if(!entries.length)return '';
  if(level>=o.depth)return escapeHTML(format(w.fieldCount,entries.length));
  return `<dl class="ld-fields">${entries.map(([key,item])=>{
   const inner=readableMarkup(item,o,level+1);if(!inner)return '';
   const wide=!isScalar(item)||(typeof item==='string'&&item.length>WIDE_TEXT);
   return `<div class="ld-field${wide?' ld-wide':''}"><dt>${escapeHTML(o.labels[key]||humanize(key))}</dt><dd>${inner}</dd></div>`;
  }).join('')}</dl>`;
 }
 return escapeHTML(String(value));
}
/**
 * The detail's fields in groups: [{label, fields: [{label, value, wide}]}]. Each group is a short heading over its
 * fields, laid out in as many columns as the pane's width allows, label over value; a long value (wide, or a list or
 * record) takes the whole width. Empty values and groups with none are left out. Values read as readableMarkup does;
 * a field may give markup instead of a value ({label, markup}) for something the view draws itself, and a field whose
 * kind is datetime, date or time reads its value (a number of seconds or milliseconds too) as that kind of time.
 * options: locale, labels, and timezone and format for its times (timeFormatter). Returns markup.
 */
export function fieldsMarkup(groups,options={}){
 const o={locale:'',...options};
 return `<div class="ld-groups">${(Array.isArray(groups)?groups:[]).map(group=>{
  const fields=(Array.isArray(group?.fields)?group.fields:[]).map(field=>{
   if(!field)return '';
   const kind=TIME_KINDS.includes(field.kind)&&readTime(field.value)?field.kind:'';
   const inner=typeof field.markup==='string'?field.markup:kind?escapeHTML(timeText(field.value,{...o,kind}))
    :readableMarkup(field.value,{...o,labels:{...(o.labels||{}),...(field.labels||{})}});
   if(!inner)return '';
   const wide=field.wide===true||(typeof field.markup!=='string'&&!isScalar(field.value))||(typeof field.value==='string'&&field.value.length>WIDE_TEXT);
   return `<div class="ld-field${wide?' ld-wide':''}"><dt>${escapeHTML(field.label||'')}</dt><dd>${inner}</dd></div>`;
  }).filter(Boolean);
  if(!fields.length)return '';
  return `<section class="ld-group">${group.label?`<h4 class="ld-group-title">${escapeHTML(group.label)}</h4>`:''}<dl class="ld-fields">${fields.join('')}</dl></section>`;
 }).join('')}</div>`;
}
/**
 * A document's content in the detail: its value as labelled fields (readableMarkup), with an Original button that shows
 * the original text instead, for when its format is what someone needs. Text that isn't structured (a plain text file)
 * is its own original and shows as it is. Returns {node, showOriginal(on)}.
 */
export function drawContent(node,{value,text,locale='',words:overrides,labels,limit=50,timezone,format}={}){
 const w=words(locale,overrides),box=document.createElement('div');box.className='ld-content';
 const tools=document.createElement('div');tools.className='ld-content-tools';
 const body=document.createElement('div');body.className='ld-content-body';
 let original=false,markup='';
 if(value!==undefined){
  // Each drawing stays well under the confined frame's 300,000 characters: fewer items when the content is large.
  for(const most of [limit,20,5,1]){markup=readableMarkup(value,{locale,words:overrides,labels,limit:most,timezone,format});if(markup.length<200000)break;}
 }
 const hasText=typeof text==='string'&&text!=='';
 // The Original button is made only when it shows: one kept off the page is forgotten by the confined surface on a
 // long-open page (surface.mjs sweep), and showOriginal() would then fail on it.
 const button=hasText&&markup?document.createElement('button'):null;
 function draw(){
  if(original||!markup){
   const pre=document.createElement('pre');pre.className='ld-original';pre.textContent=hasText?text.slice(0,200000):w.unreadable;body.replaceChildren(pre);
  }else body.innerHTML=markup;
  if(button){button.textContent=original?w.fields:w.original;button.setAttribute('aria-pressed',String(original));}
 }
 // The confined frame's elements have no childNodes: whether the button shows is known here.
 if(button){button.type='button';button.className='ld-original-toggle';button.addEventListener('click',()=>{original=!original;draw();});
  tools.append(button);box.append(tools);}
 box.append(body);node.append(box);draw();
 return {node:box,showOriginal(on){original=!!on&&hasText;draw();}};
}

const safeName=value=>String(value||'list').toLowerCase().replace(/[^a-z0-9_-]+/g,'-').slice(0,60)||'list';
const plain=value=>{try{return JSON.stringify(value);}catch{return String(Math.random());}};

/**
 * Draw a list and detail into `container` and return its controller.
 *
 * options:
 * - name: the list's name in its view ('components'); its kept values are 'list-detail.<name>'.
 * - label: the list's accessible name (also the list pane's). filter: the filter box's placeholder (the kit's "Filter" otherwise).
 * - columns: see columnsOf; a row shows at most two of them. key(row): an item's stable key (row.id, else row.key, else
 *   its name).
 * - itemName(row): how people name an item (the first column's text otherwise); AI actions find items by it.
 * - search(row): the text the filter looks in (every column's text otherwise, hidden ones too).
 * - state(row): a word set as the row's data-state, for colour (running, stopped, limited...).
 * - shows: [{id, label, test(row)}] a compact Show choice beside the filter (the first is everything).
 * - sort: {key, descending} to start with. rows: the items to start with.
 * - detail(row, pane, {data, key}): draws the chosen item; may return a function that cleans up before the next one.
 * - load(row): optional; its promise's value reaches detail and secondary as data, and its waiting seconds show in the
 *   detail pane meanwhile. A later choice wins over an earlier answer.
 * - secondary: {label, draw(row, pane, {data, key}), minWidth, foldable}: a third pane beside the detail.
 * - minList, minDetail (px): the panes' minimum widths. autoSelect (true): the first shown item opens when none is.
 * - listShare (0.34): the list pane's share of the width until someone drags the bar, so it follows the window's size
 *   (a view whose list is its main content, such as a plan with a timeline, gives it more).
 * - redraw: 'change' (the default) draws the detail again when the chosen item's data changed; 'choice' only when
 *   another item is chosen (or on redraw()), for a view that updates its open detail itself (a log it is showing stays).
 * - kept: phemacastAgentView.kept (read and write), where the places, the fold, the sort and the choice are kept.
 * - locale (phemacastAgentView.context.locale) and words: the kit's own words.
 * - The list draws no times itself, and a 'time' column sorts by instant, whatever offset its text is written with.
 *   Times in the detail (fieldsMarkup, readableMarkup, drawContent) read in the Terminal's display zone and format, from
 *   phemacastAgentView.context; a view passes timezone and format to them to name others.
 * - empty, none: what an empty list, and a filter that leaves nothing, say. onSelect(row, key): told of each choice.
 * - group(row): {key, label, rank} draws the list under headings, the sort applying within each group (sectionsOf). A
 *   heading folds its group and shows it again (a click, or Enter from the keyboard); the folds are kept.
 * - start: {filter, show, selected} to begin with (a list drawn again keeps what the person had chosen).
 * - onChange({filter, show, sort, selected}): told whenever the filter, the Show choice, the sort or the choice changes.
 */
export function mountListDetail(container,options={}){
 const o={autoSelect:true,minList:180,minDetail:240,...options};
 const w=words(o.locale,o.words),name=safeName(o.name),keptKey=KEPT_PREFIX+name;
 const columns=columnsOf(o.columns),drawn=columns.filter(column=>!column.hidden),sortables=columns.filter(column=>column.sort!==false);
 const secondary=o.secondary&&typeof o.secondary.draw==='function'?o.secondary:null;
 const panes=secondary?3:2,minSecondary=Math.max(120,Number(secondary?.minWidth)||200);
 const minList=Math.max(120,Number(o.minList)||180),minDetail=Math.max(120,Number(o.minDetail)||240);
 const keyOf=typeof o.key==='function'?o.key:row=>String(row?.id??row?.key??cellText(columns[0],row));
 const nameOf=typeof o.itemName==='function'?o.itemName:row=>cellText(columns[0],row);
 const searchOf=typeof o.search==='function'?o.search:row=>columns.map(column=>cellText(column,row)).join(' ');
 const stateOf=typeof o.state==='function'?o.state:()=>'';
 const groupOf=typeof o.group==='function'?o.group:null;
 const shows=Array.isArray(o.shows)&&o.shows.length>1?o.shows:[];
 const start=o.start&&typeof o.start==='object'?o.start:{};
 let rows=Array.isArray(o.rows)?o.rows.slice():[],order=[],sections=null,matched=[],folds=new Set(Array.isArray(start.folds)?start.folds.map(String):[]),filter=String(start.filter||''),showing=shows.some(item=>item.id===start.show)?start.show:shows[0]?.id??'';
 let selected=null,wanted=start.selected!=null?String(start.selected):null,detailFor=null,cleanup=null,token=0,drag=null,keepTimer=null,disposed=false;
 // The detail's waiting line, while its answer is on its way. A later choice stops it before clearing the pane: a line
 // left off the page is forgotten by the confined surface on a long-open page (surface.mjs sweep), and its next second
 // or its stop() would then fail.
 let detailWait=null;
 const stopDetailWait=line=>{if(line&&detailWait!==line)return;if(detailWait){detailWait.stop();detailWait=null;}};
 let sort=o.sort&&sortables.some(column=>column.key===o.sort.key)?{key:o.sort.key,descending:!!o.sort.descending}:sortables[0]?{key:sortables[0].key,descending:sortables[0].sort==='time'}:null;
 const place={list:null,secondary:null,folded:false},touched={place:false,sort:false,choice:false,folds:false};
 const id=String(Math.random()).slice(2,10),rowId=index=>`ld-${name}-${id}-${index}`;
 const below=drawn[1]?.below===true;
 const tracks=drawn.length>1?`minmax(0,1fr) ${below?'auto':drawn[1].width}`:'minmax(0,1fr)';
 const sortChoice=sortables.some(column=>column.hidden)
  ?`<select class="ld-sort" data-sort aria-label="${escapeHTML(w.sort)}">${sortables.flatMap(column=>[false,true].map(down=>`<option value="${escapeHTML(column.key)}:${down?'down':'up'}">${escapeHTML(format(down?w.down:w.up,column.label||column.key))}</option>`)).join('')}</select>`:'';
 const showChoice=shows.length?`<select class="ld-show" data-filter-show aria-label="${escapeHTML(w.show)}">${shows.map(item=>`<option value="${escapeHTML(item.id)}">${escapeHTML(item.label)}</option>`).join('')}</select>`:'';
 container.innerHTML=`<div class="ld-box" data-stack-at="${stackAt({minList,minDetail,minSecondary,panes})}"><div class="ld" data-panes="${panes}" data-empty>
<section class="ld-pane ld-list" aria-label="${escapeHTML(o.label||'')}" data-fields="${drawn.length}"${below?' data-below':''} style="--ld-columns:${escapeHTML(tracks)}">
<div class="ld-tools"><input type="search" class="ld-filter" data-filter maxlength="80" autocomplete="off" placeholder="${escapeHTML(o.filter||w.filter)}" aria-label="${escapeHTML(o.filter||w.filter)}">${showChoice}${sortChoice}<span class="ld-count"></span></div>
<div class="ld-extra"></div><p class="ld-note" role="status" hidden></p>
<div class="ld-head" role="row"></div>
<div class="ld-rows" role="listbox" tabindex="0" aria-label="${escapeHTML(o.label||'')}"></div>
</section>
<div class="ld-bar" data-bar="list" role="separator" aria-orientation="vertical" tabindex="0" aria-label="${escapeHTML(w.resize)}" title="${escapeHTML(w.resize)}"></div>
<section class="ld-pane ld-detail"></section>${secondary?`
<div class="ld-bar" data-bar="secondary" role="separator" aria-orientation="vertical" tabindex="0" aria-label="${escapeHTML(w.resize)}" title="${escapeHTML(w.resize)}"></div>
<section class="ld-pane ld-secondary" aria-label="${escapeHTML(secondary.label||'')}"><div class="ld-secondary-head">${secondary.foldable===false?'':`<button type="button" class="ld-fold" aria-expanded="true" title="${escapeHTML(w.fold)}">»</button>`}<span class="ld-secondary-title">${escapeHTML(secondary.label||'')}</span></div><div class="ld-secondary-body"></div></section>`:''}
</div></div>`;
 const grid=container.querySelector('.ld'),listPane=container.querySelector('.ld-list'),filterBox=container.querySelector('.ld-filter');
 const countNode=container.querySelector('.ld-count'),headNode=container.querySelector('.ld-head'),rowsNode=container.querySelector('.ld-rows');
 const noteNode=container.querySelector('.ld-note'),extraNode=container.querySelector('.ld-extra'),detailNode=container.querySelector('.ld-detail');
 const listBar=container.querySelector('[data-bar=list]'),sideBar=secondary?container.querySelector('[data-bar=secondary]'):null;
 const sideNode=secondary?container.querySelector('.ld-secondary'):null,sideBody=secondary?container.querySelector('.ld-secondary-body'):null;
 const foldButton=secondary?container.querySelector('.ld-fold'):null,sortBox=container.querySelector('.ld-sort'),showBox=container.querySelector('.ld-show');
 // emptySaid: what this update's empty list says instead of `empty` ('' nothing: a read that failed is not an empty place).
 let waiting=null,emptyNow=true,emptySaid=null;
 filterBox.value=filter;if(showBox)showBox.value=showing;
 const notify=()=>{if(typeof o.onChange==='function')o.onChange({filter,show:showing,sort,selected});};

 const indexOf=key=>key===null?-1:rows.findIndex(row=>keyOf(row)===key);
 const column=key=>columns.find(item=>item.key===key)||null;
 // --- kept places: read once, written a moment after the last change --------------------------------------------------
 function keep(){
  if(!o.kept?.write||disposed)return;clearTimeout(keepTimer);
  keepTimer=setTimeout(()=>{try{Promise.resolve(o.kept.write(keptKey,{list:place.list,secondary:place.secondary,folded:place.folded,sort,selected,...(groupOf?{folds:[...folds]}:{})})).catch(()=>{});}catch{}},300);
 }
 if(o.kept?.read){
  try{Promise.resolve(o.kept.read(keptKey)).then(answer=>{
   const value=answer&&typeof answer==='object'&&'value' in answer?answer.value:answer;
   if(disposed||!value||typeof value!=='object')return;
   if(!touched.place){
    if(Number.isFinite(value.list))place.list=value.list;
    if(Number.isFinite(value.secondary))place.secondary=value.secondary;
    if(secondary&&secondary.foldable!==false)place.folded=value.folded===true;
    layout();
   }
   if(!touched.sort&&value.sort&&column(value.sort.key)?.sort)sort={key:value.sort.key,descending:!!value.sort.descending};
   // The kept choice may name an item that hasn't arrived yet; it opens when it does, unless the person chose first.
   if(!touched.choice&&typeof value.selected==='string')wanted=value.selected;
   if(groupOf&&!touched.folds&&Array.isArray(value.folds))folds=new Set(value.folds.map(String));
   refresh();
  }).catch(()=>{});}catch{}
 }
 // --- layout: widths, fold, the empty detail giving its room to the list -----------------------------------------------
 function layout(){
  grid.style.gridTemplateColumns=gridTemplate({list:place.list,secondary:place.secondary,folded:place.folded,minList,minDetail,minSecondary,panes,listShare:o.listShare});
  if(secondary){
   if(place.folded)grid.setAttribute('data-folded','');else grid.removeAttribute('data-folded');
   if(foldButton){foldButton.textContent=place.folded?'«':'»';foldButton.setAttribute('aria-expanded',String(!place.folded));foldButton.title=place.folded?w.unfold:w.fold;}
  }
  if(place.list)listBar.setAttribute('aria-valuenow',String(Math.round(place.list)));
 }
 function setEmpty(empty){if(empty===emptyNow)return;emptyNow=empty;if(empty)grid.setAttribute('data-empty','');else grid.removeAttribute('data-empty');}
 // --- the list: header, rows, count -----------------------------------------------------------------------------------
 function drawHead(){
  headNode.innerHTML=drawn.map(item=>{
   const label=escapeHTML(item.label);
   if(item.sort===false)return `<span class="ld-col${item.align?' ld-end':''}">${label}</span>`;
   const state=sort?.key===item.key?(sort.descending?'descending':'ascending'):'none';
   return `<button type="button" class="ld-col${item.align?' ld-end':''}" data-ld-sort="${escapeHTML(item.key)}" aria-sort="${state}" title="${escapeHTML(format(w.sortBy,item.label||item.key))}">${label}<span class="ld-arrow">${state==='ascending'?'▲':state==='descending'?'▼':''}</span></button>`;
  }).join('');
  if(sortBox&&sort)sortBox.value=sort.key+':'+(sort.descending?'down':'up');
 }
 // One line per field, cut with an ellipsis (the whole text in its tooltip): the first field, then the second beside it
 // or under it. Every row is drawn unchosen; markChosen marks the chosen one, so the markup doesn't change with the choice.
 const unchosen=index=>`data-ld-index="${index}" aria-selected="false"`;
 function rowMarkup(index){
  const row=rows[index],state=stateOf(row);
  const cells=drawn.map((item,at)=>{
   const text=cellText(item,row);
   return `<span class="ld-cell${at?' ld-second':' ld-first'}${item.align?' ld-end':''}"${text?` title="${escapeHTML(text)}"`:''}>${escapeHTML(text)}</span>`;}).join('');
  return `<div class="ld-row" role="option" id="${rowId(index)}" ${unchosen(index)}${state?` data-state="${escapeHTML(state)}"`:''}>${cells}</div>`;
 }
 // A group's heading: a button that folds the group, with its count.
 function groupMarkup(section){
  const label=escapeHTML(section.label);
  return `<button type="button" class="ld-group-head" data-ld-group="${escapeHTML(section.key)}" aria-expanded="${!section.folded}" title="${escapeHTML(format(section.folded?w.unfoldGroup:w.foldGroup,section.label))}"><span class="ld-group-mark">${section.folded?'▸':'▾'}</span><span class="ld-group-label">${label}</span><span class="ld-group-count">${section.count}</span></button>`;
 }
 // The rows are drawn again only when their markup changed. A view may give the list the same rows again (the Forum does
 // as it loads), and a row's node replaced between a press and its release gets no click, so the person's choice was
 // lost. Unchanged rows keep their nodes, with the click, the scroll and the focus on them.
 let drawnParts=[],marked=-1;
 function drawRows(){
  // Each piece of markup stays well under the frame's 300,000-character limit for one drawing request.
  const parts=[];let part='';
  const add=html=>{if(part&&part.length+html.length>150000){parts.push(part);part='';}part+=html;};
  // While the first answer is on its way (waiting, nothing to show yet) the list says nothing: its waiting line counts
  // above, and a redraw meanwhile (the kept place arriving, a filter typed) draws no empty line.
  if(!order.length&&!sections?.length){const said=rows.length?(o.none||w.none):waiting?'':(emptySaid??(o.empty||w.empty));if(said)add(`<p class="ld-empty">${escapeHTML(said)}</p>`);}
  else if(sections)for(const section of sections){add(groupMarkup(section));if(!section.folded)for(const index of section.indexes)add(rowMarkup(index));}
  else for(const index of order)add(rowMarkup(index));
  parts.push(part);
  const at=indexOf(selected),shownAt=at>=0&&order.includes(at)?at:-1;
  if(parts.length!==drawnParts.length||parts.some((html,i)=>html!==drawnParts[i])){
   // The chosen row is drawn chosen.
   const mark=html=>shownAt>=0?html.replace(unchosen(shownAt),`data-ld-index="${shownAt}" aria-selected="true"`):html;
   const top=rowsNode.scrollTop;
   if(parts.length===1)rowsNode.innerHTML=mark(parts[0]);
   else{rowsNode.replaceChildren();for(const html of parts){const piece=document.createElement('div');piece.className='ld-chunk';piece.innerHTML=mark(html);rowsNode.append(piece);}}
   rowsNode.scrollTop=top;drawnParts=parts;marked=shownAt;
  }
  markChosen(shownAt);
 }
 // Marks the chosen row (at: its index; -1 when none is shown) and unmarks the one marked before.
 function markChosen(at){
  if(at!==marked){
   const old=marked>=0?rowsNode.querySelector(`[data-ld-index="${marked}"]`):null;if(old)old.setAttribute('aria-selected','false');
   const now=at>=0?rowsNode.querySelector(`[data-ld-index="${at}"]`):null;if(now)now.setAttribute('aria-selected','true');
   marked=now?at:-1;
  }
  if(marked>=0)rowsNode.setAttribute('aria-activedescendant',rowId(marked));else rowsNode.removeAttribute('aria-activedescendant');
 }
 // No count while the first answer is on its way: "0 items" before anything was read is not a count.
 function drawCount(){countNode.textContent=waiting&&!rows.length?'':matched.length===rows.length?(rows.length===1?w.one:format(w.count,rows.length)):format(w.some,matched.length,rows.length);}
 function compute(){
  const by=sort?column(sort.key):null;let next=sortOrder(rows,by,!!sort?.descending);
  if(showing&&shows.length){const choice=shows.find(item=>item.id===showing);if(choice&&typeof choice.test==='function')next=next.filter(index=>choice.test(rows[index]));}
  matched=filterOrder(rows,next,filter,searchOf);
  ({sections,order}=sectionsOf(rows,matched,groupOf,folds));
 }
 // The choice stays when it is still shown; otherwise the first shown opens (unless autoSelect is off), and with nothing
 // shown the detail pane goes and the list takes the width.
 function settleChoice(){
  if(wanted!==null&&!touched.choice){const kept=indexOf(wanted);if(kept>=0&&matched.includes(kept)){selected=wanted;wanted=null;}}
  const at=indexOf(selected);
  if(at>=0&&matched.includes(at))return;
  selected=o.autoSelect!==false&&order.length?keyOf(rows[order[0]]):null;
 }
 function refresh({detail=true}={}){
  if(disposed)return;
  compute();settleChoice();drawHead();drawRows();drawCount();
  if(detail)openDetail(false);
  notify();
 }
 // --- the detail (and the secondary pane) -------------------------------------------------------------------------------
 async function openDetail(force){
  const at=indexOf(selected),row=at>=0?rows[at]:null;
  setEmpty(!row);
  const signature=row?selected+(o.redraw==='choice'?'':'\u0000'+plain(row)):null;
  if(!force&&signature===detailFor)return;
  detailFor=signature;const mine=++token;
  if(typeof cleanup==='function'){try{cleanup();}catch{}}cleanup=null;
  stopDetailWait();detailNode.replaceChildren();if(sideBody)sideBody.replaceChildren();
  if(!row)return;
  let data;
  if(typeof o.load==='function'){
   const line=detailWait=waitingLine(detailNode,o.waiting,o.locale);
   try{data=await o.load(row);}
   catch(error){stopDetailWait(line);if(mine!==token||disposed)return;const p=document.createElement('p');p.className='ld-error';p.setAttribute('role','alert');p.textContent=format(w.failed,error?.message||error);detailNode.replaceChildren(p);detailFor=null;return;}
   stopDetailWait(line);if(mine!==token||disposed)return;
  }
  const done=typeof o.detail==='function'?o.detail(row,detailNode,{data,key:selected}):null;
  if(typeof done==='function')cleanup=done;
  if(secondary&&sideBody)secondary.draw(row,sideBody,{data,key:selected});
  if(typeof o.onSelect==='function')o.onSelect(row,selected);
 }
 function choose(key,{reveal=false,user=true}={}){
  if(key===selected){if(reveal)revealChosen();return;}
  if(user)touched.choice=true;
  const after=indexOf(key);
  selected=after>=0?key:null;
  markChosen(after>=0&&order.includes(after)?after:-1);
  if(reveal)revealChosen();
  keep();openDetail(false);notify();
 }
 // The first row under a heading brings its heading into view with it, so a row just pinned shows under Pinned (O7,
 // Local Chat walk round 7). Found from the groups drawn, by attribute: the confined frame's elements have no siblings.
 function headingOf(node){
  const at=Number(node.getAttribute('data-ld-index'));
  const section=sections?.find(item=>item.indexes[0]===at);
  if(!section)return null;
  return [...rowsNode.querySelectorAll('[data-ld-group]')].find(head=>head.getAttribute('data-ld-group')===section.key)||null;
 }
 function revealNode(node){
  const item=node.getBoundingClientRect(),box=rowsNode.getBoundingClientRect();
  const head=headingOf(node),top=head?Math.min(item.top,head.getBoundingClientRect().top):item.top;
  if(top<box.top)rowsNode.scrollTop=rowsNode.scrollTop-(box.top-top);
  else if(item.bottom>box.bottom)rowsNode.scrollTop=rowsNode.scrollTop+(item.bottom-box.bottom);
 }
 function revealChosen(){const at=indexOf(selected);const node=at>=0?rowsNode.querySelector(`[data-ld-index="${at}"]`):null;if(node)revealNode(node);}
 function step(by){
  if(!order.length)return;
  const at=order.indexOf(indexOf(selected));
  const next=at<0?0:Math.max(0,Math.min(order.length-1,by===Infinity?order.length-1:by===-Infinity?0:at+by));
  choose(keyOf(rows[order[next]]),{reveal:true});
 }
 const moves={ArrowDown:1,ArrowUp:-1,PageDown:10,PageUp:-10,Home:-Infinity,End:Infinity};
 rowsNode.addEventListener('keydown',event=>{const by=moves[event.key];if(by===undefined)return;event.preventDefault?.();step(by);});
 function fold(key,folded){
  if(!sections?.some(section=>section.key===key))return false;
  touched.folds=true;if(folded)folds.add(key);else folds.delete(key);
  keep();refresh({detail:false});
  rowsNode.querySelector?.(`[data-ld-group="${CSS_ESCAPE(key)}"]`)?.focus?.();
  return true;
 }
 // A row or a heading: what it stands for, {key} or {group}, read from its node and the rows it was drawn from.
 const pressable=event=>event.target?.closest?.('[data-ld-group],[data-ld-index]')||null;
 function itemOf(node){
  if(!node)return null;
  const group=node.getAttribute('data-ld-group');if(group!==null)return {group};
  const row=rows[Number(node.getAttribute('data-ld-index'))];return row?{key:keyOf(row)}:null;
 }
 function take(item){
  if(item?.group!=null){fold(item.group,!folds.has(item.group));return;}
  if(item){choose(item.key);rowsNode.focus();}
 }
 // Rows that changed are drawn again. A press on a row (or a heading) that is drawn again before the release gets no
 // click on it: the browser sends none, or sends it to the list. So the press is remembered, and a release over the same
 // item's new node takes it as its click; over anything else (the row moved away), nothing happens, as with any click.
 let pressed=null;
 rowsNode.addEventListener('pointerdown',event=>{const node=event.button?null:pressable(event);pressed=node?{node,item:itemOf(node)}:null;});
 rowsNode.addEventListener('pointerup',event=>{
  const was=pressed;if(!was?.item)return;
  let gone=true;try{gone=!was.node.isConnected;}catch{}
  // Still drawn: its own click follows.
  if(!gone)return;
  pressed=null;
  const now=itemOf(pressable(event));
  if(now&&now.key===was.item.key&&now.group===was.item.group)take(now);
 });
 rowsNode.addEventListener('click',event=>{pressed=null;take(itemOf(pressable(event)));});
 headNode.addEventListener('click',event=>{
  const node=event.target?.closest?.('[data-ld-sort]');if(!node)return;
  const key=node.getAttribute('data-ld-sort'),item=column(key);if(!item||item.sort===false)return;
  touched.sort=true;sort=sort?.key===key?{key,descending:!sort.descending}:{key,descending:item.sort==='time'};
  keep();refresh({detail:true});
 });
 if(sortBox)sortBox.addEventListener('change',()=>{const [key,way]=String(sortBox.value).split(':');if(!column(key))return;touched.sort=true;sort={key,descending:way==='down'};keep();refresh();});
 if(showBox)showBox.addEventListener('change',()=>{showing=showBox.value;refresh();});
 filterBox.addEventListener('input',()=>{filter=filterBox.value;refresh();});
 filterBox.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&filterBox.value){filterBox.value='';filter='';refresh();}
  else if(event.key==='ArrowDown'||event.key==='Enter'){event.preventDefault?.();rowsNode.focus();revealChosen();}
 });
 // --- the bars: drag with the pointer, or Left, Right, Home and End -----------------------------------------------------
 const widthOf=node=>node?node.offsetWidth||0:0;
 function sideRoom(){return secondary&&!place.folded?widthOf(sideNode)+BAR:secondary?FOLDED:0;}
 function setList(width,total){place.list=clampWidth(width,{total,minimum:minList,others:BAR+minDetail+sideRoom()});}
 function setSide(width,total){place.secondary=clampWidth(width,{total,minimum:minSecondary,others:widthOf(listPane)+BAR+minDetail+BAR});}
 // The grid listens to the pointer only while a bar is held: in the confined frame every event crosses into the view.
 const onMove=event=>{
  if(!drag)return;touched.place=true;const moved=event.clientX-drag.x;
  if(drag.which==='list')setList(drag.start+moved,drag.total);else setSide(drag.start-moved,drag.total);
  layout();
 };
 const ends=['pointerup','pointercancel','pointerleave'];
 function endDrag(){if(!drag)return;drag=null;grid.classList.remove('ld-dragging');grid.removeEventListener('pointermove',onMove);for(const type of ends)grid.removeEventListener(type,endDrag);keep();}
 function startDrag(which,event){
  if(drag)endDrag();
  drag={which,x:event.clientX,start:widthOf(which==='list'?listPane:sideNode),total:grid.clientWidth};
  grid.classList.add('ld-dragging');grid.addEventListener('pointermove',onMove);for(const type of ends)grid.addEventListener(type,endDrag);
 }
 listBar.addEventListener('pointerdown',event=>startDrag('list',event));
 if(sideBar)sideBar.addEventListener('pointerdown',event=>{if(!place.folded)startDrag('secondary',event);});
 const barKeys=(bar,which)=>bar.addEventListener('keydown',event=>{
  const total=grid.clientWidth,current=which==='list'?widthOf(listPane):widthOf(sideNode);
  const target=event.key==='ArrowLeft'?current+(which==='list'?-24:24):event.key==='ArrowRight'?current+(which==='list'?24:-24)
   :event.key==='Home'?0:event.key==='End'?Infinity:null;
  if(target===null||(which==='secondary'&&place.folded))return;
  event.preventDefault?.();touched.place=true;
  if(which==='list')setList(target===Infinity?total:target,total);else setSide(target===Infinity?total:target,total);
  layout();keep();
 });
 barKeys(listBar,'list');if(sideBar)barKeys(sideBar,'secondary');
 if(foldButton)foldButton.addEventListener('click',()=>{touched.place=true;place.folded=!place.folded;layout();keep();});

 layout();refresh();
 return {
  /** The panes, for a view that adds its own buttons (extra, under the filter) or reads them. */
  panes:{list:listPane,rows:rowsNode,detail:detailNode,secondary:sideBody,extra:extraNode},
  /** New items: the filter, sort, choice and scroll stay, and rows that didn't change keep their nodes (a click under way
   * still lands). The detail redraws only when the chosen item changed.
   * `empty` is what an empty list says for this update instead of the view's own words ('': nothing). */
  update(next,{detail=true,empty}={}){rows=Array.isArray(next)?next.slice():[];emptySaid=empty===undefined?null:String(empty??'');if(waiting){waiting.stop();waiting=null;}noteNode.hidden=true;refresh({detail});},
  rows:()=>rows.slice(),
  shown:()=>order.map(index=>rows[index]),
  selected:()=>{const at=indexOf(selected);return at>=0?rows[at]:null;},
  selectedKey:()=>selected,
  select(key){choose(String(key),{reveal:true,user:false});},
  /** Draw the chosen item again (after a save, say). */
  redraw(){openDetail(true);},
  setFilter(text){filter=String(text??'');filterBox.value=filter;refresh();},
  setSort(key,descending=false){if(!column(key)||column(key).sort===false)return false;sort={key,descending:!!descending};keep();refresh();return true;},
  /** Show only what one of the Show choices lets through ('' or the first one: everything). */
  /** Set the list pane's width as a dragged bar would (px, or a share of the width up to 1; null: the default), for a
   * view that shows something else in the list pane for a while and keeps a width for each. Answers the width set. */
  setListWidth(width){
   touched.place=true;const total=grid.clientWidth,value=Number(width);
   place.list=width==null||!(value>0)?null:clampWidth(value<=1?value*total:value,{total,minimum:minList,others:BAR+minDetail+sideRoom()});
   layout();keep();return place.list;
  },
  setShow(id){const value=String(id??'');if(!shows.some(item=>item.id===value))return false;showing=value;if(showBox)showBox.value=value;refresh();return true;},
  state:()=>({filter,show:showing,sort,selected,list:place.list,secondary:place.secondary,folded:place.folded,folds:[...folds]}),
  /** Fold a group, or show it again (group: the option above); false when no group has that key. */
  setFold(key,folded=true){return fold(String(key),!!folded);},
  /** The groups as drawn: [{key, label, count, folded}]. */
  groups:()=>(sections||[]).map(({key,label,count,folded})=>({key,label,count,folded})),
  /** A waiting line with its seconds in the list pane, until update(), note() or the returned stop(). With no rows yet
   * the list shows no empty line and no count meanwhile; update() draws them, and note() leaves an error alone. */
  wait(label){if(waiting)waiting.stop();noteNode.hidden=true;waiting=waitingLine(listPane,label||o.waiting,o.locale);rowsNode.before(waiting.node);drawRows();drawCount();const mine=waiting;return ()=>{mine.stop();if(waiting===mine)waiting=null;};},
  /** A short line over the list (an error in red). Empty text hides it. */
  note(text,error=false){if(waiting){waiting.stop();waiting=null;}noteNode.textContent=String(text||'');noteNode.hidden=!text;if(error)noteNode.classList.add('ld-error');else noteNode.classList.remove('ld-error');},
  /** Register the kit's AI actions (phemacast/agent_view/list_detail.py ai_actions declares them for the manifest). */
  handleActions(actions,{find,open}={}){
   if(!actions||typeof actions.handle!=='function')return;
   if(find)actions.handle(find,input=>{
    const value=input&&typeof input==='object'?input:{};
    if(typeof value.filter==='string'){filter=value.filter.slice(0,80);filterBox.value=filter;}
    if(typeof value.sort==='string'){const item=column(value.sort);if(!item||item.sort===false)throw Error(format(w.missing,value.sort));sort={key:item.key,descending:!!value.descending};keep();}
    refresh();
    return {shown:order.length,total:rows.length,sort,items:order.slice(0,50).map(index=>nameOf(rows[index]))};
   });
   if(open)actions.handle(open,input=>{
    const wanted=String(input?.item??'').trim(),lower=wanted.toLowerCase();
    let at=rows.findIndex(row=>String(nameOf(row)).toLowerCase()===lower||keyOf(row)===wanted);
    if(at<0)at=rows.findIndex(row=>String(nameOf(row)).toLowerCase().includes(lower));
    if(!wanted||at<0)throw Error(format(w.missing,wanted));
    if(!order.includes(at)){filter='';filterBox.value='';showing=shows[0]?.id??'';if(showBox)showBox.value=showing;refresh({detail:false});}
    choose(keyOf(rows[at]),{reveal:true});
    return {opened:nameOf(rows[at])};
   });
  },
  dispose(){disposed=true;clearTimeout(keepTimer);if(waiting)waiting.stop();stopDetailWait();if(typeof cleanup==='function'){try{cleanup();}catch{}}container.replaceChildren();},
 };
}
