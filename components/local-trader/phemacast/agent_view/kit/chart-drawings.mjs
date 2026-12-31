/**
 * Drawings a viewer makes on a chart ("phemacast:chart/1"): a trend line, a ray, a horizontal and a vertical line, a
 * parallel channel, a rectangle, a Fibonacci retracement, a measure (change, percent and bars between two points) and a
 * text. Each is anchored to [time in epoch ms, value] on one panel, so it follows zoom, pan and a log scale, and may
 * carry a style (chart-edit.mjs). The
 * chart's container keeps them (its user's state); this module only checks, measures, hits, moves and draws them.
 */
import {finite,round,segmentDistance,lowerBound} from './chart-math.mjs';
import {svg,set,say} from './chart-dom.mjs';
import {cleanStyle,styleClass,TEXT_CHARS} from './chart-edit.mjs';

export const DRAWING_TOOLS=Object.freeze(['trend','ray','hline','vline','channel','rect','fib','measure','text']);
/** How many anchors each tool has: one click places a line, a channel's third anchor sets its width. */
export const ANCHORS=Object.freeze({hline:1,vline:1,text:1,channel:3});
const anchorsOf=type=>ANCHORS[type]||2;
export const FIB_LEVELS=Object.freeze([0,.236,.382,.5,.618,.786,1]);
export const MOST_DRAWINGS=50;
const ID=/^[A-Za-z0-9_-]{1,32}$/,NAME=/^[A-Za-z][A-Za-z0-9_]{0,63}$/;
let made=0;
/** A new drawing's id: short, unique in this chart. */
export const drawingId=()=>'d'+Date.now().toString(36)+(made++%1296).toString(36);
const anchor=([time,value])=>[Math.round(time),Number(value.toPrecision(10))];

/** Drawings as a chart keeps them: known tools, finite anchors (one for a horizontal line, two for the others),
 * unique ids, at most `most`; `scope` passes through, anything else is dropped. */
export function cleanDrawings(list,most=MOST_DRAWINGS){
  const kept=[],ids=new Set();
  for(const item of Array.isArray(list)?list:[]){
    if(kept.length>=most)break;
    if(!item||typeof item!=='object'||!DRAWING_TOOLS.includes(item.type)||!ID.test(String(item.id))||ids.has(item.id)||!NAME.test(String(item.panel)))continue;
    const want=anchorsOf(item.type),points=Array.isArray(item.points)?item.points.slice(0,want):[];
    if(points.length!==want||points.some(p=>!Array.isArray(p)||!finite(Number(p[0]))||!finite(Number(p[1]))))continue;
    ids.add(item.id);
    kept.push({id:item.id,type:item.type,panel:item.panel,points:points.map(p=>anchor([Number(p[0]),Number(p[1])])),
      ...(typeof item.scope==='string'&&item.scope.length<=200?{scope:item.scope}:{}),
      ...(cleanStyle(item.style)?{style:cleanStyle(item.style)}:{}),
      ...(item.type==='text'&&typeof item.text==='string'?{text:Array.from(item.text).slice(0,TEXT_CHARS).join('')}:{})});
  }
  return kept;
}

/** A drawing just made, completed: a channel gets its third anchor, the parallel line a little above its first two. */
export function completed(drawing,y){
  if(drawing.type!=='channel'||drawing.points.length>2)return drawing;
  const [[time,value]]=drawing.points,above=y?.invert?.(y(value)-24);
  return {...drawing,points:[...drawing.points,anchor([time,finite(above)?above:value])]};
}

/** Where a drawing lies on a panel: `x` maps times, `y` values, [left, right] is the plot's width and `xs` the times of
 * the chart's bars (a measure counts them). Anchors are its handles; segments are what a pointer can grab; a rectangle
 * and a measure also have their box, a channel its fill, a retracement its levels, a measure its text. */
export function drawingShape(drawing,x,y,[left,right],xs=[]){
  const anchors=drawing.points.map(([time,value])=>[x(time),y(value)]),[bottom,top]=[Math.max(...y.range),Math.min(...y.range)];
  if(drawing.type==='hline'){const level=anchors[0][1];return {anchors,segments:[[left,level,right,level]]};}
  if(drawing.type==='vline'){const at=anchors[0][0];return {anchors,segments:[[at,top,at,bottom]]};}
  if(drawing.type==='text'){const [[ax,ay]]=anchors,wide=Math.max(12,Array.from(drawing.text||'').length*7+8);
    return {anchors,segments:[],box:[ax-4,ay-15,wide,20],label:{x:ax,y:ay}};}
  const [[ax,ay],[bx,by]]=anchors;
  if(drawing.type==='trend')return {anchors,segments:[[ax,ay,bx,by]]};
  if(drawing.type==='ray'){  // from the first anchor through the second to the plot's edge
    const end=bx===ax?[bx,by>ay?bottom:top]:(()=>{const edge=bx>ax?right:left;return [edge,ay+(by-ay)*(edge-ax)/(bx-ax)];})();
    return {anchors,segments:[[ax,ay,...end]]};}
  if(drawing.type==='channel'){  // the parallel line runs through the third anchor's value at the first anchor's time
    const third=drawing.points[2],shift=third?y(third[1])-ay:0,handles=[anchors[0],anchors[1],[ax,ay+shift]],upper=[ax,ay+shift,bx,by+shift];
    return {anchors:handles,segments:[[ax,ay,bx,by],upper],fill:[[ax,ay],[bx,by],[bx,by+shift],[ax,ay+shift]]};}
  if(drawing.type==='measure'){
    const [[t0,v0],[t1,v1]]=drawing.points,change=v1-v0,bars=Math.abs(lowerBound(xs,Math.max(t0,t1)+1e-9)-lowerBound(xs,Math.min(t0,t1)));
    return {anchors,box:[Math.min(ax,bx),Math.min(ay,by),Math.abs(bx-ax),Math.abs(by-ay)],segments:[[ax,ay,bx,by]],
      measure:{change,percent:v0?change/Math.abs(v0)*100:null,bars,x:(ax+bx)/2,y:Math.min(ay,by)-6}};}
  if(drawing.type==='rect')return {anchors,box:[Math.min(ax,bx),Math.min(ay,by),Math.abs(bx-ax),Math.abs(by-ay)],
    segments:[[ax,ay,bx,ay],[bx,ay,bx,by],[bx,by,ax,by],[ax,by,ax,ay]]};
  // Level 1 is the first anchor and level 0 the second, as a retracement is drawn from one swing to the next.
  const [[,first],[,second]]=drawing.points,from=Math.min(ax,bx),to=Math.max(ax,bx);
  const levels=FIB_LEVELS.map(level=>{const value=second+(first-second)*level;return {level,value,y:y(value)};});
  return {anchors,levels,from,to,segments:[[ax,ay,bx,by],...levels.map(l=>[from,l.y,to,l.y])]};
}

/** The drawing near (px, py): {index, handle} with the anchor grabbed, or -1 for its body; null when none is near. The
 * latest drawn wins, and a handle before any body. */
export function hitDrawing(shapes,px,py,reach=6){
  for(let i=shapes.length-1;i>=0;i--){
    const handle=shapes[i]?.anchors.findIndex(([ax,ay])=>Math.hypot(px-ax,py-ay)<=reach+1)??-1;
    if(handle>=0)return {index:i,handle};
  }
  for(let i=shapes.length-1;i>=0;i--){
    const shape=shapes[i];if(!shape)continue;
    if(shape.segments.some(s=>segmentDistance(px,py,...s)<=reach))return {index:i,handle:-1};
    const box=shape.box;
    if(box&&px>=box[0]&&px<=box[0]+box[2]&&py>=box[1]&&py<=box[1]+box[3])return {index:i,handle:-1};
  }
  return null;
}

/** The drawing moved by (dx, dy) pixels: one anchor when `handle` names it, else all of them. Moving on screen keeps a
 * drawing's shape on a log scale too. */
export function movedDrawing(drawing,dx,dy,x,y,handle=-1){
  return {...drawing,points:drawing.points.map((point,i)=>handle>=0&&i!==handle?point:
    anchor([x.invert(x(point[0])+dx),y.invert(y(point[1])+dy)]).map((value,k)=>finite(value)?value:point[k]))};
}

/** A layer of drawings: draw(list) with {drawing, shape, selected} each, reusing each drawing's elements by id. `words`
 * translates the measure's "bars". */
export function drawingLayer(parent,format,words=text=>text){
  const shown=new Map();
  const part=(group,tag,cls)=>svg(tag,{class:cls},group);
  const make=(drawing,shape)=>{
    const group=svg('g',{class:'pc-chart-drawing'},parent),parts={group,type:drawing.type};
    if(drawing.type==='rect'||drawing.type==='measure')parts.box=part(group,'rect','pc-chart-drawing-fill');
    if(drawing.type==='channel'){parts.fill=part(group,'path','pc-chart-drawing-fill');parts.upper=part(group,'line','pc-chart-drawing-line');}
    if(drawing.type==='measure')parts.text=part(group,'text','pc-chart-drawing-label');
    if(drawing.type==='text'){parts.text=part(group,'text','pc-chart-drawing-text');parts.handles=shape.anchors.map(()=>svg('circle',{class:'pc-chart-handle',r:4},group));return parts;}
    if(drawing.type==='fib'){parts.levels=FIB_LEVELS.map(()=>part(group,'line','pc-chart-drawing-line'));
      parts.labels=FIB_LEVELS.map(()=>part(group,'text','pc-chart-drawing-label'));}
    parts.line=part(group,drawing.type==='rect'?'path':'line',drawing.type==='fib'?'pc-chart-drawing-line pc-chart-drawing-guide':'pc-chart-drawing-line');
    if(drawing.type==='hline')parts.label=part(group,'text','pc-chart-drawing-label');
    parts.handles=shape.anchors.map(()=>svg('circle',{class:'pc-chart-handle',r:4},group));
    return parts;
  };
  const line=(element,[x1,y1,x2,y2])=>{set(element,'x1',round(x1));set(element,'y1',round(y1));set(element,'x2',round(x2));set(element,'y2',round(y2));};
  return (list,editing=null)=>{
    const ids=new Set(list.map(item=>item.drawing.id));
    for(const [id,parts] of shown)if(!ids.has(id)){parts.group.remove?.();shown.delete(id);}
    for(const {drawing,shape,selected} of list){
      let parts=shown.get(drawing.id);
      if(!parts||parts.type!==drawing.type||parts.handles.length!==shape.anchors.length){parts?.group.remove?.();parts=make(drawing,shape);shown.set(drawing.id,parts);}
      set(parts.group,'class','pc-chart-drawing pc-chart-drawing-'+drawing.type+styleClass(drawing.style)+(selected?' pc-chart-selected':''));
      const [first]=shape.segments;
      if(shape.label){set(parts.text,'x',round(shape.label.x));set(parts.text,'y',round(shape.label.y));
        say(parts.text,(drawing.text||'')+(editing===drawing.id?'▏':''));}
      if(shape.box&&parts.box){const [bx,by,bw,bh]=shape.box;
        for(const [name,value] of [['x',bx],['y',by],['width',Math.max(1,bw)],['height',Math.max(1,bh)]])set(parts.box,name,round(value));}
      if(shape.fill){set(parts.fill,'d','M'+shape.fill.map(([px,py])=>`${round(px)},${round(py)}`).join('L')+'Z');line(parts.upper,shape.segments[1]);}
      if(shape.measure){const {change,percent,bars,x:mx,y:my}=shape.measure;
        set(parts.text,'x',round(mx));set(parts.text,'y',round(my));set(parts.text,'text-anchor','middle');
        say(parts.text,`${change>0?'+':''}${format(change)}${percent===null?'':` (${percent>0?'+':''}${percent.toFixed(2)}%)`} · ${bars} ${words('bars')}`);}
      if(drawing.type==='rect')set(parts.line,'d',shape.segments.map(([x1,y1,x2,y2],i)=>(i?'L':`M${round(x1)},${round(y1)}L`)+`${round(x2)},${round(y2)}`).join('')+'Z');
      else if(first)line(parts.line,first);
      if(parts.label){set(parts.label,'x',round(first[2]-4));set(parts.label,'y',round(first[3]-4));set(parts.label,'text-anchor','end');
        say(parts.label,format(drawing.points[0][1]));}
      shape.levels?.forEach((level,i)=>{line(parts.levels[i],[shape.from,level.y,shape.to,level.y]);
        set(parts.labels[i],'x',round(shape.from+4));set(parts.labels[i],'y',round(level.y-3));
        say(parts.labels[i],`${(level.level*100).toFixed(1).replace(/\.0$/,'')}% ${format(level.value)}`);});
      shape.anchors.forEach(([ax,ay],i)=>{set(parts.handles[i],'cx',round(ax));set(parts.handles[i],'cy',round(ay));
        set(parts.handles[i],'visibility',selected?'visible':'hidden');});
    }
  };
}

/**
 * Lines a view shows over a panel that the viewer neither draws nor moves, such as the levels its alerts watch (decision
 * C8): `{id, panel, points: [[time, value]] or two, extend, label}`. One point is a level across
 * the plot, two a line through them, carried on to the plot's edge unless `extend` is false. At most MOST_GUIDES; a
 * label at most GUIDE_CHARS characters.
 */
export const MOST_GUIDES=12,GUIDE_CHARS=40;
export function cleanGuides(list){
  const kept=[];
  for(const item of Array.isArray(list)?list:[]){
    if(kept.length>=MOST_GUIDES)break;
    if(!item||typeof item!=='object'||!NAME.test(String(item.panel)))continue;
    const points=Array.isArray(item.points)?item.points.slice(0,2):[];
    if(!points.length||points.some(p=>!Array.isArray(p)||!finite(Number(p[1]))||points.length>1&&!finite(Number(p[0]))))continue;
    kept.push({id:ID.test(String(item.id))?String(item.id):'g'+kept.length,panel:String(item.panel),points:points.map(p=>[Number(p[0])||0,Number(p[1])]),
      extend:item.extend!==false,label:typeof item.label==='string'?Array.from(item.label).slice(0,GUIDE_CHARS).join(''):''});
  }
  return kept;
}
/** Where a guide lies on a panel: its segment, or null when it has no value scale. */
export function guideShape(guide,x,y,[left,right]){
  if(guide.points.length<2){const level=y(guide.points[0][1]);return finite(level)?{segments:[[left,level,right,level]]}:null;}
  const [[ax,ay],[bx,by]]=guide.points.map(([time,value])=>[x(time),y(value)]);
  if(![ax,ay,bx,by].every(finite))return null;
  if(!guide.extend||bx===ax)return {segments:[[ax,ay,bx,by]]};
  const at=px=>ay+(by-ay)*(px-ax)/(bx-ax);  // carried on both ways, as Local Alerts reads a line that is not cut at its points
  return {segments:[[left,at(left),right,at(right)]]};
}
/** A layer of guides: draw(list) with {guide, shape} each, a dashed line and its label at its right end. */
export function guideLayer(parent){
  const shown=new Map();
  return list=>{
    const ids=new Set(list.map(item=>item.guide.id));
    for(const [id,parts] of shown)if(!ids.has(id)){parts.group.remove?.();shown.delete(id);}
    for(const {guide,shape} of list){
      let parts=shown.get(guide.id);
      if(!parts){const group=svg('g',{class:'pc-chart-guide'},parent);parts={group,line:svg('line',{class:'pc-chart-guide-line'},group),
        label:svg('text',{class:'pc-chart-guide-label','text-anchor':'end'},group)};shown.set(guide.id,parts);}
      const [x1,y1,x2,y2]=shape.segments[0],[ex,ey]=x2>=x1?[x2,y2]:[x1,y1];
      for(const [name,value] of [['x1',x1],['y1',y1],['x2',x2],['y2',y2]])set(parts.line,name,round(value));
      set(parts.label,'x',round(ex-4));set(parts.label,'y',round(ey-4));say(parts.label,guide.label);
    }
  };
}
