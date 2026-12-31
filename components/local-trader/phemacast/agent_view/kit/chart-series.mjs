/**
 * How the chart kit draws each series ("phemacast:chart/1"): lines, areas, bars, markers, candles and labels, what the
 * crosshair readout says for each, and the relative scales. On a `percent` or `indexed` panel each series is shown
 * against its own first value in the span in view, recomputed as the viewer zooms and pans: percent change from it, or
 * an index that starts at 100. A series whose first value is zero cannot be shown so and is left out. chart.mjs places
 * the series; this module only draws them.
 */
import {finite,round,lowerBound,nearestIndex,visibleRange,tickFormatter,thinCandles,thinPoints,labelWidth} from './chart-math.mjs';
import {svg as node,set,say as write,pool} from './chart-dom.mjs';

export const SERIES_KINDS=Object.freeze(['line','area','bars','markers','candles','labels']);
/** Where each relative scale starts a series: the level its origin line marks. */
export const RELATIVE=Object.freeze({percent:0,indexed:100});
export const MOST_LABELS=200,LABEL_CHARS=20;
const LABEL_SIZE=10,LABEL_GAP=2;  // chart.css .pc-chart-label-text; the least room between two texts written
const same=value=>value;

/** A series' value → its shown value. Itself on a linear or log panel; on a relative one, against the series' first
 * value in `view`. Null when that value is zero or not finite: the series is left out of the panel. */
export function relativeTo(mode,series,view){
  if(mode!=='percent'&&mode!=='indexed')return same;
  const at=Math.min(lowerBound(series.xs,view[0]),series.points.length-1),base=series.points[at]?.y;
  if(!finite(base)||base===0)return null;
  return mode==='percent'?value=>(value/base-1)*100:value=>value/base*100;
}
/** The widest a relative scale can read for these values (each one against any other), so an axis is wide enough for
 * any span a viewer pans to. */
export function relativeSpan(mode,values){
  let low=Infinity,high=0;
  for(const value of values){const size=Math.abs(value);if(size>0&&finite(size)){if(size<low)low=size;if(size>high)high=size;}}
  const ratio=high>0&&finite(high/low)?high/low:1;
  return mode==='percent'?[(1/ratio-1)*100,(ratio-1)*100]:[100/ratio,100*ratio];
}
/** A panel's formats: tick(ticks) gives an axis label format and value one shown value. A percent panel reads signed
 * ("+12.3%", "−4%", "0%"); the others read plain numbers. */
export function panelFormats(mode,locale,valueLabel){
  if(mode!=='percent')return {tick:ticks=>tickFormatter(ticks,locale),value:valueLabel};
  const signed=(format,value)=>(value>0?'+':value<0?'−':'')+format(Math.abs(value))+'%';
  return {tick:ticks=>{const plain=tickFormatter(ticks,locale);return value=>signed(plain,value);},value:value=>signed(valueLabel,value)};
}

/** A series' point at time t: exact for bars, markers, candles and labels; the last value so far for lines and areas. */
export function pointAt(series,t){
  const xs=series.xs,i=nearestIndex(xs,t);
  if(i<0)return -1;
  if(xs[i]===t)return i;
  if(!(series.kind==='line'||series.kind==='area')||t<xs[0]||t>xs[xs.length-1])return -1;
  return xs[i]<t?i:i-1;
}
/** What the readout says for a series at time t: {point, text}. `format` reads shown values and `raw` the series' own;
 * on a relative panel the shown value is followed by the series' own in parentheses. A candle names its open, high, low
 * and close with `ohlc`, the viewer's words for them (開 高 低 收 in Chinese). Labels list each mark's detail, else its
 * text (with no series name when the series names a detail: its words stand alone), and say nothing at a time with no
 * mark. */
export function readoutText(s,t,format,raw,relative,ohlc=['O','H','L','C']){
  const k=pointAt(s,t),point=k<0?null:s.points[k],to=s.to,name=s.label??'';
  if(!point||!to)return {point:null,text:s.kind==='labels'?'':`${name} –`};
  const shown=value=>format(to(value)),own=relative?` (${raw(point.y)})`:'';
  if(s.kind==='labels'){const texts=[];
    for(let i=k;i<s.points.length&&s.xs[i]===t&&texts.length<4;i++){const said=s.points[i].detail||s.points[i].text;if(said)texts.push(said);}
    const said=texts.join(' · ');
    return {point,text:said&&s.detail?said:`${name} ${said||shown(point.y)+own}`};}
  const [o,h,l,c]=ohlc,body=s.kind==='candles'?`${o} ${shown(point.o)} ${h} ${shown(point.h)} ${l} ${shown(point.l)} ${c} ${shown(point.y)}`:shown(point.y);
  return {point,text:`${name} ${body}${own}`};
}

/** The elements one series draws with, made once under its group `g`. */
export function seriesShapes(g,s){
  const shapes={g};
  if(s.kind==='candles')for(const way of ['rise','fall','flat'])shapes[way]=[node('path',{class:`pc-chart-wick pc-chart-${way}`},g),node('path',{class:`pc-chart-candle pc-chart-${way}`},g)];
  else if(s.kind==='labels'){
    for(const way of ['up','down','flat'])shapes[way]=node('path',{class:`pc-chart-label-mark pc-chart-label-${way}`},g);
    shapes.texts=pool(g,parent=>node('text',{class:'pc-chart-label-text','text-anchor':'middle'},parent),
      (element,item)=>{set(element,'x',item.x);set(element,'y',item.y);write(element,item.text);});
  }else{
    if(s.kind==='area')for(const way of ['up','down'])shapes[way]=node('path',{class:`pc-chart-area pc-chart-area-${way}`},g);
    shapes.mark=node(s.kind==='line'||s.kind==='area'?'polyline':'path',{class:s.kind==='bars'?'pc-chart-bar':s.kind==='markers'?'pc-chart-marker':'pc-chart-line'},g);
  }
  return shapes;
}

/** What one series draws for the span in `view`, for either backend: `parts` are paths in drawing order, each with
 * the classes chart.css colours it by ({key, cls, d}; a line also carries its polyline `points`), and `texts` are label
 * texts ({x, y, text, t}, t the time each marks). `x` maps times and `axis` shown values; `s.to` gives a value's shown value (null: the series is
 * left out, and this is null). Lines, areas, bars and markers thin to the pixels; candles merge per pixel column;
 * labels mark the latest MOST_LABELS in view and write the texts that fit (writtenTexts). */
export function seriesDrawing(s,x,axis,view){
  if(!s.to)return null;
  const to=s.to,y=value=>axis(to(value)),[first,last]=visibleRange(s.xs,view),slice=s.points.slice(first,last+1),parts=[],texts=[];
  if(s.kind==='labels'){
    // An up mark sits under its point and a down mark over it, unless the plot's edge would cut it: then it turns over.
    const d={up:'',down:'',flat:''},[low,high]=[Math.max(...axis.range),Math.min(...axis.range)];
    for(const pt of slice.filter(pt=>pt.x>=view[0]&&pt.x<=view[1]).slice(-MOST_LABELS)){
      const cx=round(x(pt.x)),cy=round(y(pt.y)),way=pt.tone>0?'up':pt.tone<0?'down':'flat';
      const under=way==='up'?cy+22<=low:way==='down'&&cy-15<high;
      d[way]+=way==='flat'?`M${round(cx-3)},${cy}a3,3 0 1,0 6,0a3,3 0 1,0 -6,0`
        :way==='up'?(under?`M${cx},${round(cy+3)}l4,7h-8z`:`M${cx},${round(cy-10)}l4,7h-8z`)
        :(under?`M${cx},${round(cy+10)}l4,-7h-8z`:`M${cx},${round(cy-3)}l4,-7h-8z`);
      if(pt.text)texts.push({x:cx,y:round(way==='flat'?cy-6:under?cy+20:cy-13),text:cut(pt.text),t:pt.x});
    }
    for(const way in d)parts.push({key:way,cls:`pc-chart-label-mark pc-chart-label-${way}`,d:d[way]});
    return {parts,texts:writtenTexts(texts,[x(view[0]),x(view[1])])};
  }
  const points=s.kind==='candles'?thinCandles(slice,x):thinPoints(slice,x);
  let gap=Infinity;for(let i=1;i<points.length;i++)gap=Math.min(gap,x(points[i].x)-x(points[i-1].x)||Infinity);
  if(s.kind==='candles'){
    const w=Math.min(24,Math.max(1,finite(gap)?gap*.7:8)),paths={rise:['',''],fall:['',''],flat:['','']};
    for(const pt of points){
      const at=round(x(pt.x)),top=y(Math.max(pt.o,pt.y)),body=Math.max(1,Math.abs(y(pt.o)-y(pt.y))),path=paths[pt.y>pt.o?'rise':pt.y<pt.o?'fall':'flat'];
      path[0]+=`M${at},${round(y(pt.h))}V${round(y(pt.l))}`;path[1]+=`M${round(at-w/2)},${round(top)}h${round(w)}v${round(body)}h${-round(w)}z`;
    }
    for(const way in paths)parts.push({key:way+'0',cls:`pc-chart-wick pc-chart-${way}`,d:paths[way][0]},{key:way+'1',cls:`pc-chart-candle pc-chart-${way}`,d:paths[way][1]});
  }else if(s.kind==='line'||s.kind==='area'){
    const xy=points.map(pt=>[round(x(pt.x)),round(y(pt.y))]);
    if(s.kind==='area'){const [up,down]=areaPaths(xy,round(axis(s.level)));parts.push({key:'up',cls:'pc-chart-area pc-chart-area-up',d:up},{key:'down',cls:'pc-chart-area pc-chart-area-down',d:down});}
    parts.push({key:'mark',cls:'pc-chart-line',d:xy.length?'M'+xy.map(([px,py])=>`${px},${py}`).join('L'):'',points:xy.map(([px,py])=>`${px},${py}`).join(' ')});
  }else if(s.kind==='bars'){
    const [d0,d1]=axis.domain,base=axis(Math.min(Math.max(0,d0),d1)),w=Math.min(40,Math.max(1,finite(gap)?gap*.7:8));
    parts.push({key:'mark',cls:'pc-chart-bar',d:points.map(pt=>{const level=y(pt.y),h=round(Math.max(1,Math.abs(base-level)));
      return `M${round(x(pt.x)-w/2)},${round(Math.min(level,base))}h${round(w)}v${h}h${-round(w)}z`;}).join('')});
  }else parts.push({key:'mark',cls:'pc-chart-marker',d:points.map(pt=>`M${round(x(pt.x)-3)},${round(y(pt.y))}a3,3 0 1,0 6,0a3,3 0 1,0 -6,0`).join('')});
  return {parts,texts};
}

/** Of label texts in time order ({x, y, text, t}), those written: each kept inside the plot's edges [left, right], and
 * one that would overlap a text already written left out, the latest first, so a crowded chart stays readable. Every
 * mark is still drawn, the readout still says each one's text, and zooming in writes more. */
export function writtenTexts(texts,[left,right]){
  const written=[],boxes=[];
  for(let i=texts.length-1;i>=0;i--){
    const item=texts[i],half=labelWidth(item.text,LABEL_SIZE)/2;
    const x=round(Math.max(left+half,Math.min(right-half,item.x))),box=[x-half-LABEL_GAP,x+half+LABEL_GAP,item.y-LABEL_SIZE,item.y+3];
    if(boxes.some(([l,r,top,bottom])=>box[0]<r&&box[1]>l&&box[2]<bottom&&box[3]>top))continue;
    boxes.push(box);written.unshift({...item,x});
  }
  return written;
}

/** Draws one series on its SVG shapes (seriesShapes), as seriesDrawing gives it; returns the label texts drawn. */
export function paintSeries(shapes,s,x,axis,view){
  if(!s.to||shapes.out){shapes.out=!s.to;set(shapes.g,'visibility',s.to?'visible':'hidden');if(!s.to)return [];}
  const {parts,texts}=seriesDrawing(s,x,axis,view),part=Object.fromEntries(parts.map(item=>[item.key,item]));
  if(s.kind==='labels'){for(const way of ['up','down','flat'])set(shapes[way],'d',part[way].d||'M0,0');shapes.texts(texts);}
  else if(s.kind==='candles')for(const way of ['rise','fall','flat']){const body=part[way+'1'].d;
    set(shapes[way][0],'d',part[way+'0'].d||'M0,0');set(shapes[way][1],'d',body||'M0,0');
    set(shapes[way][1],'visibility',body?'visible':'hidden');set(shapes[way][0],'visibility',body?'visible':'hidden');}
  else if(s.kind==='line'||s.kind==='area'){set(shapes.mark,'points',part.mark.points);
    if(s.kind==='area'){set(shapes.up,'d',part.up.d||'M0,0');set(shapes.down,'d',part.down.d||'M0,0');}}
  else set(shapes.mark,'d',part.mark.d||'M0,0');
  return texts;
}
/** The time of the mark whose text is at (px, py) among the label texts drawn (seriesDrawing), or null; of texts that
 * overlap there, the one centred nearest. A text spans many bars, so the crosshair goes to its mark's own. */
export function textMark(texts,px,py){
  let time=null,nearest=Infinity;
  for(const {x,y,text,t} of texts){const away=Math.abs(px-x);
    if(away<=labelWidth(text,LABEL_SIZE)/2&&py>=y-LABEL_SIZE&&py<=y+3&&away<nearest){nearest=away;time=t;}}
  return time;
}

/** The fill between a line (pixel points, in time order) and its base's pixel level: [above, below] as paths, split
 * where the line crosses the level. A side the line never reaches is ''. */
export function areaPaths(points,level){
  if(points.length<2||!finite(level))return ['',''];
  const run=[points[0]];
  for(let i=1;i<points.length;i++){
    const [ax,ay]=points[i-1],[bx,by]=points[i];
    if((ay-level)*(by-level)<0)run.push([round(ax+(bx-ax)*(level-ay)/(by-ay)),level]);
    run.push(points[i]);
  }
  const end=run[run.length-1][0];
  const side=pick=>run.some(([,py])=>pick(py,level)!==level)?`M${run[0][0]},${level}${run.map(([px,py])=>`L${px},${pick(py,level)}`).join('')}L${end},${level}Z`:'';
  return [side(Math.min),side(Math.max)];  // above the base is higher on screen: the smaller pixel y
}

const cut=text=>{const chars=Array.from(text);return chars.length>LABEL_CHARS?chars.slice(0,LABEL_CHARS-1).join('')+'…':text;};
/** The line a relative panel marks its origin with (0% or 100), hidden when it is out of the plot. */
export function paintOrigin(line,axis,level,[left,right,top,bottom]){
  const at=axis?axis(level):NaN,shown=finite(at)&&at>=top&&at<=bottom;
  set(line,'visibility',shown?'visible':'hidden');
  if(shown){for(const [name,value] of [['x1',left],['x2',right],['y1',round(at)],['y2',round(at)]])set(line,name,value);}
}
