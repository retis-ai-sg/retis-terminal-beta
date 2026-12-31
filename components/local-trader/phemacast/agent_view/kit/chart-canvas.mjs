/**
 * The chart kit's canvas backend ("phemacast:chart/1"). A chart with many bars draws each panel's grid and series on
 * one canvas instead of SVG paths, through the canvas's own drawPaths(frames), which its host provides: a page that
 * offers it, or the confined view runtime once it does. The kit hands over paths and texts tagged with chart.css's
 * classes, and the host colours them from the page's own styles, so the kit keeps no colour, reads no pixels back and
 * names no URL. One call draws every panel of a frame. Where no host offers drawPaths, the chart draws in SVG as before;
 * axes, the crosshair, drawings and tags stay in SVG either way, over the canvas.
 *
 * A frame: {canvas, size: [width, height] (the panel's SVG units), clip: [x, y, width, height] (its plot), items}.
 * An item is a path {d, cls, group?} filled and stroked as chart.css styles those classes, or a text
 * {text, x, y, anchor, cls, group?}. `group` is the classes of the series group the item sits in (its colour).
 */
import {html} from './chart-dom.mjs';

// chars: every panel's paths in one call together, within the confined runtime's 300,000-character crossing.
export const PATH_LIMITS=Object.freeze({frames:8,items:256,chars:240000,texts:200,text:64});
const PATH=/^[MmLlHhVvZzAa0-9.,\s-]*$/;

/** Whether a host draws paths on a canvas here: a canvas made for the test carries drawPaths. */
export function canvasOffered(options){
  if(options?.canvas===false||typeof document==='undefined'||typeof document.createElement!=='function')return false;
  try{return typeof html('canvas').drawPaths==='function';}catch{return false;}  // the confined runtime may refuse a canvas
}
/** A panel's canvas under its SVG, in `parent` (a stage the SVG sits in too). */
export function panelCanvas(parent){
  const canvas=html('canvas','pc-chart-canvas',parent);canvas.setAttribute('aria-hidden','true');return canvas;
}
/** One panel's frame: its grid path, then each series' parts and texts in order, within PATH_LIMITS. `budget` is the
 * call's path characters left ({chars}), shared by its panels; a path past it is left out. */
export function pathFrame(canvas,size,clip,grid,drawn,budget={chars:PATH_LIMITS.chars}){
  const items=[];let texts=0;
  const add=item=>{
    if(items.length>=PATH_LIMITS.items)return;
    if('d' in item){if(!item.d||!PATH.test(item.d)||item.d.length>budget.chars)return;budget.chars-=item.d.length;}
    else if(texts++>=PATH_LIMITS.texts)return;
    items.push(item);
  };
  if(grid)add({d:grid,cls:'pc-chart-grid'});
  for(const {color,drawing} of drawn){
    const group=`pc-chart-series pc-chart-c${color}`;
    for(const part of drawing.parts)add({d:part.d,cls:part.cls,group});
    for(const t of drawing.texts)add({text:String(t.text).slice(0,PATH_LIMITS.text),x:t.x,y:t.y,anchor:'middle',cls:'pc-chart-label-text',group});
  }
  return {canvas,size,clip,items};
}
/** Draws a frame's panels in one call; false when the host refused, so the chart can draw in SVG instead. */
export function drawFrames(frames){
  const shown=frames.slice(0,PATH_LIMITS.frames);
  if(!shown.length)return true;
  try{shown[0].canvas.drawPaths(shown);return true;}catch{return false;}
}
