/**
 * Editing drawings on a chart ("phemacast:chart/1"): each drawing's style (one of eight colours, a solid, dashed or
 * dotted line, and a width of 1 to 3), undo and redo of a viewer's edits, a magnet that snaps a point to the nearest
 * bar's open, high, low or close, and the keys and the box that type a text drawing. Colours come from chart.css
 * through class names, never inline values. chart.mjs edits; this module only checks, cycles, remembers and snaps.
 */
import {finite,nearestIndex} from './chart-math.mjs';
import {html,set} from './chart-dom.mjs';

export const STYLE_COLORS=8,LINES=Object.freeze(['solid','dashed','dotted']),WIDTHS=Object.freeze([1,2,3]),TEXT_CHARS=60;

/** A drawing's style as a chart keeps it, {color, line, width}, or null for the default look. */
export function cleanStyle(style){
  if(!style||typeof style!=='object')return null;
  const color=Number.isInteger(style.color)&&style.color>=0&&style.color<STYLE_COLORS?style.color:null;
  const line=LINES.includes(style.line)&&style.line!=='solid'?style.line:null,width=WIDTHS.includes(style.width)&&style.width!==1?style.width:null;
  if(color===null&&line===null&&width===null)return null;
  return {...(color===null?{}:{color}),...(line?{line}:{}),...(width?{width}:{})};
}
/** The classes chart.css draws a style with: ' pc-chart-dc<n> pc-chart-dl-<line> pc-chart-dw-<width>'. */
export function styleClass(style){
  const s=cleanStyle(style);if(!s)return '';
  return (s.color===undefined?'':` pc-chart-dc${s.color}`)+(s.line?` pc-chart-dl-${s.line}`:'')+(s.width?` pc-chart-dw-${s.width}`:'');
}
/** The style with one part (`color`, `line` or `width`) moved to its next choice, round again to the first. Colours
 * go from the default through 1 to 7 and back to the default: colour 0 is a blue close to the default one, so the first
 * press shows a clear change (a drawing kept with colour 0 still draws in it, and moves on to 1). */
export function nextStyle(style,part){
  const s={color:-1,line:'solid',width:1,...(cleanStyle(style)||{})};
  if(part==='color')s.color=s.color<0?1:s.color+1<STYLE_COLORS?s.color+1:-1;
  else if(part==='line')s.line=LINES[(LINES.indexOf(s.line)+1)%LINES.length];
  else if(part==='width')s.width=WIDTHS[(WIDTHS.indexOf(s.width)+1)%WIDTHS.length];
  if(s.color<0)delete s.color;
  return cleanStyle(s);
}

/** Undo and redo over whole lists of drawings: record(before) keeps the list as it was before an edit. */
export function editHistory(most=50){
  const past=[],future=[];
  const copy=list=>JSON.parse(JSON.stringify(list||[]));
  return {
    record(before){past.push(copy(before));if(past.length>most)past.shift();future.length=0;},
    undo(now){if(!past.length)return null;future.push(copy(now));return past.pop();},
    redo(now){if(!future.length)return null;past.push(copy(now));return future.pop();},
    get canUndo(){return past.length>0;},get canRedo(){return future.length>0;},
  };
}

/**
 * The point a magnet takes for a pointer at (px, py): the open, high, low or close (or a line's value) of the bar
 * nearest in time, the one nearest on screen, when it lies within `reach` pixels; else null. `points` are one series'
 * points, `x` maps times and `y` values.
 */
export function snapPoint(points,xs,x,y,px,py,reach=24){
  if(!points?.length||!finite(px)||!finite(py))return null;
  const i=nearestIndex(xs,x.invert(px)),point=points[i];if(!point)return null;
  const values=[point.o,point.h,point.l,point.y].filter(finite);
  let best=null,distance=Infinity;
  for(const value of values){const d=Math.abs(y(value)-py);if(d<distance){distance=d;best=value;}}
  return best!==null&&distance<=reach?[point.x,best]:null;
}

/** A text drawing's text after one key: a printable character adds itself, Backspace takes the last off. Null when
 * the key isn't one the text takes. */
export function typed(text,key){
  const chars=Array.from(String(text||''));
  if(key==='Backspace')return chars.slice(0,-1).join('');
  if(typeof key!=='string'||Array.from(key).length!==1||/[\u0000-\u001f\u007f]/.test(key))return null;
  return chars.length<TEXT_CHARS?chars.join('')+key:chars.join('');
}

/** A value axis's domain stretched `k` times about its middle (k > 1 shows more, so the series look flatter). */
export function stretched([a,b],k,log=false){
  if(!(k>0)||k===1||!finite(a)||!finite(b))return [a,b];
  if(log&&a>0&&b>0){const m=Math.sqrt(a*b),r=Math.pow(b/a,k/2);return [m/r,m*r];}
  const m=(a+b)/2,h=(b-a)/2*k;return [m-h,m+h];
}
/** The stretch after dragging a value axis `dy` pixels from `k`: down shows more, up less, kept between 0.05 and 20. */
export const stretchBy=(k,dy)=>Math.min(20,Math.max(.05,(k>0?k:1)*Math.exp((Number(dy)||0)/120)));

/**
 * The box a text drawing is typed in: a real input in `container`, placed over the drawing, so an input method
 * (Chinese, Japanese, Korean) composes into it, which single keys on the chart never could. open(text, place) shows it
 * with the text in it and takes the focus; onText(text) follows its every change; leaving it calls onLeave(). `listen`
 * registers a listener the chart removes on dispose, and `drop(target)` removes one element's.
 */
export function textBox(container,{listen,drop,say=t=>t,onText,onLeave}){
  let input=null,before='';
  const read=element=>{let value='';try{value=String(element.value??'');}catch{}
    return Array.from(value.replace(/[\u0000-\u001f\u007f]/g,'')).slice(0,TEXT_CHARS).join('');};
  const box={
    made:0,get input(){return input;},get before(){return before;},
    /** place: {left, top, width} in pixels within the container. */
    open(text,place){
      box.close();const element=input=html('input','pc-chart-text-input',container);before=String(text||'');box.made++;
      try{element.type='text';element.maxLength=TEXT_CHARS;element.value=before;}catch{}
      set(element,'aria-label',say('Text'));set(element,'autocomplete','off');set(element,'spellcheck','false');
      try{for(const name of ['left','top','width'])if(Number.isFinite(place?.[name]))element.style[name]=Math.round(place[name])+'px';}catch{}
      const changed=()=>{if(input===element)onText(read(element));};
      listen(element,'input',changed);listen(element,'change',changed);listen(element,'blur',()=>{if(input===element)onLeave();});
      // Focused once the click that placed it is over: the press itself would move the focus to the chart.
      if(typeof setTimeout==='function')setTimeout(()=>{if(input===element)element.focus?.();},0);else element.focus?.();
    },
    /** What the box says now, or null when it is closed. */
    text(){return input?read(input):null;},
    set(text){if(input)try{input.value=text;}catch{}},
    close(){const element=input;if(!element)return;input=null;drop(element);element.remove?.();},
  };
  return box;
}
