/**
 * The chart kit's arithmetic ("phemacast:chart/1"): ticks, scales, parsing, thinning, formats and the visible time
 * span a viewer zooms and pans. Pure functions only; chart.mjs draws with them.
 */
export const PANEL_HEIGHTS=Object.freeze({short:120,medium:180,tall:260});
export const SECOND=1e3,MINUTE=6e4,HOUR=36e5,DAY=864e5,MONTH=30.44*DAY;
const TIME_STEPS=[SECOND,2*SECOND,5*SECOND,15*SECOND,30*SECOND,MINUTE,2*MINUTE,5*MINUTE,15*MINUTE,30*MINUTE,
  HOUR,2*HOUR,3*HOUR,6*HOUR,12*HOUR,DAY,2*DAY,7*DAY,14*DAY];
const MONTH_STEPS=[1,2,3,6];
export const finite=Number.isFinite,round=value=>Math.round(value*10)/10;

/** Round steps of 1, 2 or 5 x 10^n inside [min, max], free of float noise. */
export function niceTicks(min,max,count=5){
  if(!finite(min)||!finite(max))return [];
  if(min>max)[min,max]=[max,min];
  if(min===max)return [min];
  const raw=(max-min)/Math.min(50,Math.max(1,Math.round(count)||1));
  if(!finite(raw))return [min,max];
  let power=Math.floor(Math.log10(raw)),factor=raw/10**power;
  factor=factor>=Math.sqrt(50)?10:factor>=Math.sqrt(10)?5:factor>=Math.sqrt(2)?2:1;
  if(factor===10){factor=1;power+=1;}
  const ticks=[];
  if(power<0){
    const inverse=10**-power/factor;let first=Math.round(min*inverse),last=Math.round(max*inverse);
    if(first/inverse<min)first++;if(last/inverse>max)last--;
    for(let i=first;i<=last;i++)ticks.push(i/inverse||0);
  }else{
    const step=factor*10**power;let first=Math.round(min/step),last=Math.round(max/step);
    if(first*step<min)first++;if(last*step>max)last--;
    for(let i=first;i<=last;i++)ticks.push(i*step||0);
  }
  return ticks;
}

/** Maps [d0, d1] onto [r0, r1]; a zero-width domain maps to the middle of the range. */
export function linearScale([d0,d1],[r0,r1]){
  const span=d1-d0,scale=value=>span?r0+(value-d0)/span*(r1-r0):(r0+r1)/2;
  scale.invert=position=>r1!==r0?d0+(position-r0)/(r1-r0)*span:d0;
  scale.domain=[d0,d1];scale.range=[r0,r1];
  return scale;
}

/**
 * At most count + 1 calendar-aligned instants (epoch ms) inside [min, max].
 * `offset` is the zone offset in ms, or a function of the instant, so days start at
 * local midnight, weeks on Monday, and months on the 1st.
 */
export function timeTicks(min,max,count=5,offset=0){
  if(!finite(min)||!finite(max))return [];
  if(min>max)[min,max]=[max,min];
  if(min===max)return [min];
  const target=(max-min)/Math.max(1,Math.round(count)||1);
  if(target<SECOND)return niceTicks(min,max,count);
  const zone=typeof offset==='function'?offset:()=>offset,start=zone(min);
  const instant=local=>local-zone(local-start),low=min+start,high=max+zone(max),ticks=[];
  const keep=local=>{const time=instant(local);if(time>=min&&time<=max)ticks.push(time);};
  const step=TIME_STEPS.find(candidate=>candidate>=target);
  if(step){
    const shift=step>=7*DAY?4*DAY:0;  // 1970-01-05 was a Monday.
    for(let local=Math.ceil((low-shift)/step)*step+shift;local<=high;local+=step)keep(local);
    return ticks;
  }
  const months=MONTH_STEPS.find(candidate=>candidate*MONTH>=target)??12*niceUp(target/(12*MONTH));
  const first=new Date(low);let year=first.getUTCFullYear(),month=first.getUTCMonth();
  if(months>=12){const years=months/12;year-=((year%years)+years)%years;month=0;}else month-=month%months;
  for(let i=0;i<1000;i++){const local=Date.UTC(year,month+i*months,1);if(local>high)break;keep(local);}
  return ticks;
}
const niceUp=value=>{const power=10**Math.floor(Math.log10(Math.max(value,1)));return [1,2,5,10].map(f=>f*power).find(s=>s>=value);};

const toTime=value=>{
  if(value instanceof Date)return value.getTime();
  if(typeof value==='number')return value;
  if(typeof value!=='string')return NaN;
  const text=value.trim();return /^-?\d+(\.\d+)?$/.test(text)?Number(text):Date.parse(text);
};
const toNumber=value=>typeof value==='number'?value:typeof value==='string'&&value.trim()?Number(value):NaN;
const matches=(row,where)=>!where||row[where.field]===where.equals||
  (row[where.field]!=null&&String(row[where.field])===String(where.equals));
const shortText=value=>typeof value==='string'||typeof value==='number'?String(value).trim().slice(0,80):'';
/** A label's tone: 1 for 'up' or a positive number, -1 for 'down' or a negative one, 0 otherwise. */
export function toneOf(value){
  const word=typeof value==='string'?value.trim().toLowerCase():'';
  if(word==='up')return 1;if(word==='down')return -1;
  const number=toNumber(value);return number>0?1:number<0?-1:0;
}

/** One series' rows as [{x: epoch ms, y}] (candles add o, h, l; labels add text and tone, and detail when
 * the series names one), filtered by `where`, finite
 * only, sorted by x. */
export function seriesPoints(rows,series){
  const xField=series?.x||'timestamp',points=[],candle=series?.kind==='candles',labels=series?.kind==='labels';
  for(const row of Array.isArray(rows)?rows:[]){
    if(!row||typeof row!=='object'||!matches(row,series?.where))continue;
    const x=toTime(row[xField]),y=toNumber(row[series?.y]);
    if(!finite(x)||!finite(y))continue;
    if(labels){points.push({x,y,text:series.text?shortText(row[series.text]):'',tone:series.tone?toneOf(row[series.tone]):0,...(series.detail?{detail:shortText(row[series.detail])}:{})});continue;}
    if(!candle){points.push({x,y});continue;}
    const o=toNumber(row[series.open]),h=toNumber(row[series.high]),l=toNumber(row[series.low]);
    if(finite(o)&&finite(h)&&finite(l))points.push({x,y,o,h:Math.max(h,o,y),l:Math.min(l,o,y)});
  }
  return points.sort((a,b)=>a.x-b.x);
}

/** Candles merged per pixel column once they outnumber the pixels: first open, last close, highest high, lowest low. */
export function thinCandles(points,x){
  const columns=Math.abs(x.range[1]-x.range[0]);
  if(points.length<=columns)return points;
  const kept=[];let column=null,merged=null;
  for(const point of points){
    const at=Math.round(x(point.x));
    if(at!==column){if(merged)kept.push(merged);column=at;merged={...point};}
    else{merged.y=point.y;merged.h=Math.max(merged.h,point.h);merged.l=Math.min(merged.l,point.l);}
  }
  if(merged)kept.push(merged);
  return kept;
}
/** Whether rising prices are drawn red, as Chinese, Japanese and Korean readers expect. */
export const risesRed=locale=>/^(zh|ja|ko)\b/i.test(String(locale||''));

/** Index of the value closest to x in an ascending array; ties go to the earlier one. */
export function nearestIndex(sortedXs,x){
  if(!sortedXs?.length||!finite(x))return -1;
  let low=0,high=sortedXs.length-1;
  while(low<high){const middle=(low+high)>>1;if(sortedXs[middle]<x)low=middle+1;else high=middle;}
  return low>0&&x-sortedXs[low-1]<=sortedXs[low]-x?low-1:low;
}

/** Padded [low, high] over the values and band edges; never zero-height, [0, 1] when empty. */
export function extent(values,bands=[]){
  let low=Infinity,high=-Infinity;
  const add=value=>{if(finite(value)){if(value<low)low=value;if(value>high)high=value;}};
  for(const value of values||[])add(value);
  for(const band of bands||[]){add(band?.value);add(band?.from);add(band?.to);}
  if(low>high)return [0,1];
  const span=high-low,pad=span>0?(finite(span)?span*.06:0):(low?Math.abs(low)*.05:.5);
  const a=Math.max(-Number.MAX_VALUE,low-pad),b=Math.min(Number.MAX_VALUE,high+pad);
  return a<b?[a,b]:[low-1,high+1];
}

/** Keeps the lowest and highest point of each pixel column once a series outnumbers the pixels. */
export function thinPoints(points,x){
  const columns=Math.abs(x.range[1]-x.range[0]);
  if(points.length<=4*columns)return points;
  const kept=[];let column=null,low=null,high=null;
  const flush=()=>{if(low)kept.push(...(low===high?[low]:low.x<=high.x?[low,high]:[high,low]));};
  for(const point of points){
    const at=Math.round(x(point.x));
    if(at!==column){flush();column=at;low=high=point;}
    else{if(point.y<low.y)low=point;if(point.y>high.y)high=point;}
  }
  flush();return kept;
}

function numberFormatter(locale,options){
  for(const tag of [locale,'en']){
    try{const format=new Intl.NumberFormat(tag,options);format.format(1);
      return value=>{try{return format.format(value);}catch{return String(value);}};}catch{}
  }
  return value=>String(value);
}
/** Axis labels: compact notation for large magnitudes, otherwise the decimals the step needs. */
export function tickFormatter(ticks,locale='en'){
  const step=ticks.length>1?Math.abs(ticks[1]-ticks[0]):Math.abs(ticks[0])||1;
  const largest=Math.max(0,...ticks.map(Math.abs));
  return numberFormatter(locale,largest>=1e4
    ?{notation:'compact',maximumSignificantDigits:Math.min(21,Math.max(2,Math.ceil(Math.log10(largest/step))+1))}
    :{maximumFractionDigits:Math.min(10,Math.max(0,-Math.floor(Math.log10(step))))});
}
/** Readout values: two decimals, four significant digits below one, compact from a million. */
export function valueFormatter(locale='en'){
  const compact=numberFormatter(locale,{notation:'compact',maximumSignificantDigits:4}),
    plain=numberFormatter(locale,{maximumFractionDigits:2}),small=numberFormatter(locale,{maximumSignificantDigits:4});
  return value=>{const size=Math.abs(value);return size>=1e6?compact(value):size>=1||size===0?plain(value):small(value);};
}
export function dateFormatter(locale,timezone,options){
  for(const [tag,zone] of [[locale,timezone],[locale,'UTC'],['en','UTC']]){
    try{const format=new Intl.DateTimeFormat(tag,{...options,timeZone:zone});format.format(0);
      return value=>{try{return format.format(value);}catch{return new Date(value).toISOString();}};}catch{}
  }
  return value=>new Date(value).toISOString();
}
/** Offset (ms) of `timezone` at an instant, read once per hour through formatToParts. */
export function zoneOffsets(timezone){
  let format;const cache=new Map();
  try{format=new Intl.DateTimeFormat('en-US',{timeZone:timezone,hourCycle:'h23',year:'numeric',month:'numeric',
    day:'numeric',hour:'numeric',minute:'numeric',second:'numeric'});format.formatToParts(0);}catch{return ()=>0;}
  return time=>{
    const hour=Math.floor(time/HOUR);if(cache.has(hour))return cache.get(hour);
    let offset=0;
    try{const part={};for(const {type,value} of format.formatToParts(hour*HOUR))part[type]=Number(value);
      offset=Date.UTC(part.year,part.month-1,part.day,part.hour%24,part.minute,part.second)-hour*HOUR;}catch{}
    if(!finite(offset))offset=0;cache.set(hour,offset);return offset;
  };
}

/** Maps [d0, d1] (both above zero) onto [r0, r1] by their logarithms. */
export function logScale([d0,d1],[r0,r1]){
  const l0=Math.log10(d0),l1=Math.log10(d1),inner=linearScale([l0,l1],[r0,r1]);
  const scale=value=>value>0?inner(Math.log10(value)):r0;
  scale.invert=position=>10**inner.invert(position);
  scale.domain=[d0,d1];scale.range=[r0,r1];scale.log=true;
  return scale;
}
/** Ticks for a log axis: round numbers inside one decade, else 1, 2 and 5 of each decade (thinned to about count). */
export function logTicks(min,max,count=5){
  if(!(min>0)||!finite(max)||max<=min)return niceTicks(min,max,count);
  if(max/min<10)return niceTicks(min,max,count);
  const ticks=[];
  for(let power=Math.floor(Math.log10(min));power<=Math.ceil(Math.log10(max));power++)
    for(const factor of [1,2,5]){const value=Number((factor*10**power).toPrecision(12));if(value>=min&&value<=max)ticks.push(value);}
  if(ticks.length<=count*1.6)return ticks;
  const decades=ticks.filter(value=>Math.abs(Math.log10(value)-Math.round(Math.log10(value)))<1e-9);
  const step=Math.max(1,Math.ceil(decades.length/count));
  return decades.filter((_,i)=>i%step===0);
}
/** Padded [low, high] for a log axis over the values above zero and the band edges. */
export function logExtent(values,bands=[]){
  const logs=[];
  for(const value of values||[])if(value>0&&finite(value))logs.push(Math.log10(value));
  for(const band of bands||[])for(const value of [band?.value,band?.from,band?.to])if(value>0&&finite(value))logs.push(Math.log10(value));
  if(!logs.length)return [1,10];
  const [low,high]=extent(logs);return [10**low,10**high];
}

/** The first index whose value is at least x in an ascending array (its length when none is). */
export function lowerBound(sorted,x){
  let low=0,high=sorted.length;
  while(low<high){const middle=(low+high)>>1;if(sorted[middle]<x)low=middle+1;else high=middle;}
  return low;
}
/** [first, last] indices of the points inside [from, to], with one more on each side so lines reach the edges. */
export function visibleRange(sortedXs,[from,to]){
  const n=sortedXs.length;if(!n)return [0,-1];
  return [Math.max(0,lowerBound(sortedXs,from)-1),Math.min(n-1,lowerBound(sortedXs,to+1e-9))];
}
/** The smallest step between distinct times, Infinity with fewer than two. */
export function smallestGap(sortedXs){
  let gap=Infinity;
  for(let i=1;i<sortedXs.length;i++){const step=sortedXs[i]-sortedXs[i-1];if(step>0&&step<gap)gap=step;}
  return gap;
}

/**
 * A time span [from, to] kept inside what a chart can show: no narrower than `least`, no wider than a quarter more
 * than all its data, starting no earlier than the data, and ending at most a third of the span past the last time,
 * room to draw into the future.
 */
export function clampView([from,to],{full,least=0}){
  const [x0,x1]=full,all=x1-x0;
  if(!(all>0))return [x0,x1];
  let width=Math.min(Math.max(to-from,Math.min(least,all)),all*1.25);
  if(!(width>0))width=all;
  let start=Math.max(x0,Math.min(from,x1+width/3-width));
  return [start,start+width];
}
/** The span zoomed by `factor` (above one zooms out) around the time `anchor`, which stays where it is on screen. */
export function zoomView([from,to],factor,anchor,limits){
  if(!finite(factor)||factor<=0)return clampView([from,to],limits);
  const at=finite(anchor)?Math.min(to,Math.max(from,anchor)):(from+to)/2,share=to>from?(at-from)/(to-from):.5;
  const [a,b]=clampView([from,from+(to-from)*factor],limits),width=b-a;
  return clampView([at-share*width,at+(1-share)*width],limits);
}
/** The span moved by `shift` ms (positive moves later), keeping its width. */
export function panView([from,to],shift,limits){
  return clampView(finite(shift)?[from+shift,to+shift]:[from,to],limits);
}
/**
 * The span [from, to] (ms) after `zoom` ('in', 'out') then `pan` ('earlier', 'later', 'start', 'end'), `times` presses
 * each (1 to 10), as + and -, the arrow keys, Home and End move it: in `axis`'s positions (barAxis) within `limits`
 * (clampView), so on evenly spaced bars a press keeps the bars' count, where a length in time would count weekends.
 */
export function movedView(span,{zoom,pan,times=1}={},axis,limits){
  const n=Math.max(1,Math.min(10,Math.floor(Number(times))||1));
  let [a,b]=clampView([axis.at(span[0]),axis.at(span[1])],limits);
  for(let i=0;i<n&&(zoom==='in'||zoom==='out');i++)[a,b]=zoomView([a,b],zoom==='in'?1/1.25:1.25,(a+b)/2,limits);
  const width=b-a,[f0,f1]=limits.full;
  if(pan==='start'||pan==='end')[a,b]=clampView(pan==='start'?[f0,f0+width]:[f1-width,f1],limits);
  else if(pan==='earlier'||pan==='later')for(let i=0;i<n;i++)[a,b]=panView([a,b],(pan==='later'?1:-1)*(b-a)/8,limits);
  return [axis.time(a),axis.time(b)];
}

/**
 * The axis a chart places time on. Spaced evenly (`even`), bar i of the sorted distinct times sits at position i, a time
 * between two bars sits between their places, and a time before the first or after the last bar continues at the usual
 * step between bars, so weekends, holidays and nights take no room. Otherwise position is time. Returns {at(t), time(u)}.
 */
export function barAxis(sortedXs,even){
  const xs=sortedXs||[],n=xs.length;
  if(!even||n<2)return {even:false,at:t=>t,time:u=>u};
  const gaps=[];for(let i=1;i<n;i++)if(xs[i]>xs[i-1])gaps.push(xs[i]-xs[i-1]);
  gaps.sort((a,b)=>a-b);const step=gaps[gaps.length>>1]||1;
  const at=t=>{
    if(!finite(t))return NaN;
    if(t<=xs[0])return (t-xs[0])/step;if(t>=xs[n-1])return n-1+(t-xs[n-1])/step;
    const i=lowerBound(xs,t);if(xs[i]===t)return i;
    return i-1+(t-xs[i-1])/(xs[i]-xs[i-1]);
  };
  const time=u=>{
    if(!finite(u))return NaN;
    if(u<=0)return xs[0]+u*step;if(u>=n-1)return xs[n-1]+(u-n+1)*step;
    const i=Math.floor(u),f=u-i;return f?xs[i]+f*(xs[i+1]-xs[i]):xs[i];
  };
  return {even:true,at,time};
}
/** A time scale over `axis` (barAxis): the span [from, to] in ms onto [r0, r1] through the axis's positions. */
export function axisScale(axis,[from,to],range){
  const inner=linearScale([axis.at(from),axis.at(to)],range),scale=t=>inner(axis.at(t));
  scale.invert=position=>axis.time(inner.invert(position));
  scale.domain=[from,to];scale.range=[...range];
  return scale;
}
const periodOf=(step,months)=>months
  ?local=>{const d=new Date(local);return Math.floor((d.getUTCFullYear()*12+d.getUTCMonth())/months);}
  :local=>Math.floor((local-(step>=7*DAY?4*DAY:0))/step);
/**
 * Axis ticks on an evenly spaced axis: the bars among xs[first..last] that open a new calendar period (a day, a week,
 * a month and so on, in the zone `offset` gives), for the smallest period that leaves at most count + 1 of them, and
 * none closer than a fraction of the shown bars to the one before. Returns {ticks, step} (step in ms, months as MONTH
 * multiples).
 */
/** About how wide a label is drawn at `size` px: a wide character (CJK, full-width) about the font size, any other
 * about 0.62 of it. */
export function labelWidth(text,size=11){
  let width=0;for(const ch of String(text??''))width+=/[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff60\uffe0-\uffe6]/.test(ch)?size:size*.62;
  return width;
}
/** The time axis's labels that fit side by side, left to right: one is left out when it would start less than `gap` px
 * after the one before ends, by its text-anchor (a walk of 2026-12-05 read 「2026年11月2026年12月」 at a
 * narrow chart's edge, where the last label is drawn ending at the tick). */
export function spacedLabels(labels,{size=11,gap=6}={}){
  const kept=[];let end=-Infinity;
  for(const label of labels){
    const width=labelWidth(label.text,size),anchor=label['text-anchor'];
    const from=anchor==='end'?label.x-width:anchor==='start'?label.x:label.x-width/2;
    if(from<end+gap)continue;
    kept.push(label);end=from+width;
  }
  return kept;
}

export function barTicks(sortedXs,first,last,count=5,offset=0){
  const xs=sortedXs||[];if(!xs.length||last<first)return {ticks:[],step:0};
  first=Math.max(0,first);last=Math.min(xs.length-1,last);
  const zone=typeof offset==='function'?offset:()=>offset,local=t=>t+zone(t),most=Math.max(1,Math.round(count)||1)+1;
  const steps=[...TIME_STEPS.map(step=>[step,0]),...[1,2,3,6,12,24,60,120,240].map(months=>[months*MONTH,months])];
  const opening=([step,months])=>{
    const period=periodOf(step,months),ticks=[];let before=first>0?period(local(xs[first-1])):null;
    for(let i=first;i<=last;i++){const now=period(local(xs[i]));if(now!==before)ticks.push(i);before=now;}
    return ticks;
  };
  let chosen=null,step=0;
  for(const candidate of steps){const ticks=opening(candidate);if(ticks.length<=most){chosen=ticks;step=candidate[0];break;}}
  if(!chosen){chosen=[];const every=Math.ceil((last-first+1)/most);for(let i=first;i<=last;i+=every)chosen.push(i);step=xs[last]-xs[first];}
  const room=(last-first+1)/(most*2),kept=[];
  for(const i of chosen)if(!kept.length||i-kept[kept.length-1]>=room)kept.push(i);
  return {ticks:kept.map(i=>xs[i]),step};
}

/** Distance from (px, py) to the segment (ax, ay)-(bx, by), in the same units. */
export function segmentDistance(px,py,ax,ay,bx,by){
  const dx=bx-ax,dy=by-ay,length=dx*dx+dy*dy;
  const t=length?Math.max(0,Math.min(1,((px-ax)*dx+(py-ay)*dy)/length)):0;
  return Math.hypot(px-ax-t*dx,py-ay-t*dy);
}
