/**
 * One panel of a chart ("phemacast:chart/1"): its legend, its svg (and canvas when the host offers one), the plot that
 * clips the series, bands, drawings, the latest-value tags and the crosshair readout. Made once per drawing; chart.mjs
 * places everything in it on each frame.
 */
import {finite,round} from './chart-math.mjs';
import {html,svg as node,set,say as write,pool} from './chart-dom.mjs';
import {seriesShapes} from './chart-series.mjs';
import {drawingLayer,guideLayer} from './chart-drawings.mjs';
import {panelCanvas} from './chart-canvas.mjs';

export const READOUT=18,TAG=14;

/** `p` is a prepared panel, `last` whether it carries the time axis; the rest is the chart's size and words. */
export function drawPanel(p,last,{container,canvasOn,W,left,right,plotWidth,description,emptyText,say,valueLabel}){
  const box=html('div','pc-chart-panel',container),head=html('div','pc-chart-head',box);
  if(p.spec?.title)html('strong','pc-chart-panel-title',head,p.spec.title);
  if(p.series.length){
    const legend=html('div','pc-chart-legend',head);
    for(const s of p.series){
      const key=html('span','pc-chart-key',legend);
      html('span',`pc-chart-swatch pc-chart-swatch-${s.kind} pc-chart-c${s.color}`,key);html('span',null,key,s.label??'');
    }
  }
  p.top=READOUT+2;p.bottom=p.top+p.plot;
  const H=p.bottom+(last?22:6),stage=canvasOn?html('div','pc-chart-stage',box):box;
  const v={p,last,canvas:canvasOn?panelCanvas(stage):null,size:[W,H],svg:node('svg',{class:'pc-chart-svg',width:W,height:H,viewBox:`0 0 ${W} ${H}`,role:'img',
    'aria-label':p.spec?.title||description?.title||null},stage)};
  v.grid=node('path',{class:'pc-chart-grid'},v.svg);
  node('line',{class:'pc-chart-baseline',x1:left,x2:W-right,y1:p.bottom,y2:p.bottom},v.svg);
  v.labels=pool(v.svg,parent=>node('text',{class:'pc-chart-axis-label'},parent),(element,label)=>{
    for(const name of ['x','y','text-anchor'])set(element,name,label[name]);write(element,label.text);});
  if(p.empty){const why=p.series.map(s=>emptyText?.[s.dataset]).find(text=>typeof text==='string'&&text);
    node('text',{class:'pc-chart-empty',x:round((left+W-right)/2),y:round(p.top+p.plot/2+4),'text-anchor':'middle'},v.svg,why||say('No data'));}
  // The plot clips what it draws: a nested svg whose view box is its own place, so coordinates stay the chart's.
  const plot=node('svg',{class:'pc-chart-plot',x:left,y:p.top,width:plotWidth,height:p.plot,viewBox:`${left} ${p.top} ${plotWidth} ${p.plot}`},v.svg);
  // A band's tone (up or down) shades it as rising or falling prices are drawn, by the viewer's locale.
  const tone=band=>band.tone==='up'||band.tone==='down'?' pc-chart-band-'+band.tone:'';
  v.bands=p.bandSide?p.bands.map(band=>finite(band.value)
    ?{band,line:node('line',{class:'pc-chart-band-line'+tone(band),x1:left,x2:W-right},plot),label:band.label?node('text',{class:'pc-chart-band-label',x:W-right-4,'text-anchor':'end'},plot,band.label):null}
    :{band,rect:node('rect',{class:'pc-chart-band'+tone(band),x:left,width:plotWidth},plot),label:band.label?node('text',{class:'pc-chart-band-label',x:left+4},plot,band.label):null}):[];
  if(p.relative)v.origin=node('line',{class:'pc-chart-origin',visibility:'hidden'},plot);
  v.series=p.series.filter(s=>s.points.length).map(s=>({s,shapes:v.canvas?null:seriesShapes(node('g',{class:`pc-chart-series pc-chart-c${s.color}`},plot),s)}));
  v.guides=guideLayer(plot);  // under the viewer's drawings, which stay the ones a press takes
  v.drawings=drawingLayer(plot,valueLabel,say);
  v.tags=pool(v.svg,parent=>{const g=node('g',null,parent);return {g,box:node('rect',{rx:2,height:TAG},g),text:node('text',{class:'pc-chart-last-label'},g)};},
    (tag,item)=>{set(tag.g,'class',item.cls);set(tag.box,'x',item.side==='left'?1:W-right+1);set(tag.box,'y',round(item.y-TAG/2));
      set(tag.box,'width',(item.side==='left'?left:right)-2);set(tag.text,'x',item.side==='left'?left-4:W-right+4);set(tag.text,'y',round(item.y+4));
      set(tag.text,'text-anchor',item.side==='left'?'end':'start');write(tag.text,item.text);});
  v.cross=node('g',{class:'pc-chart-cross',visibility:'hidden'},v.svg);
  node('rect',{class:'pc-chart-readout-bg',x:left,y:1,width:plotWidth,height:READOUT-2,rx:3},v.cross);
  v.line=node('line',{class:'pc-chart-crosshair',x1:left,x2:left,y1:p.top,y2:p.bottom},v.cross);
  v.level=node('line',{class:'pc-chart-crosshair pc-chart-crosshair-level',x1:left,x2:W-right,visibility:'hidden'},v.cross);
  const readout=node('text',{class:'pc-chart-readout',x:left+6,y:READOUT-5},v.cross);v.time=node('tspan',{class:'pc-chart-readout-time'},readout);
  // A label's words lead the readout, so a narrow chart cuts the figures after them, not the event.
  v.rows=[...p.series].sort((a,b)=>(b.kind==='labels')-(a.kind==='labels')).map(s=>({s,key:node('tspan',{class:`pc-chart-readout-key pc-chart-c${s.color}`,dx:10},readout,'●'),
    value:node('tspan',{dx:3},readout),dot:node('circle',{class:`pc-chart-focus pc-chart-c${s.color}`,r:3.5,visibility:'hidden'},v.cross)}));
  v.scales={};return v;
}
