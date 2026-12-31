/**
 * Several charts side by side for the chart kit ("phemacast:chart/1"): two to four cells, each its own chart with its
 * own description and rows, laid out in columns (two or three) or two by two, stacked on a narrow width. Their
 * crosshairs follow each other by time, so one instant reads across every cell. chart.mjs draws each cell; this module
 * only lays them out and links them.
 */
import {html} from './chart-dom.mjs';

export const MOST_CELLS=4,LEAST_CELL=320;
const GAP=6;

/** Where `count` cells go at a width: {columns, rows}. Two side by side, three side by side while each is LEAST_CELL
 * pixels wide or more and else two by two (three cells of 300 px cut each chart's toolbar and legend), four two by two,
 * one column on a narrow width. */
export function gridShape(count,width){
  const n=Math.max(1,Math.min(MOST_CELLS,Math.round(count)||1));
  if(width<480)return {columns:1,rows:n};
  if(n===4||n===3&&(width-GAP*2)/3<LEAST_CELL)return {columns:2,rows:2};
  return {columns:n,rows:1};
}

/**
 * Draws `cells` ([{description, data, options}]) in a grid in `root` with `render` (renderChart). Options: width,
 * height (shared by the rows), sync (default true: crosshairs follow each other) and every option a cell's chart
 * takes, under its own. Returns {charts, dispose(), state()} (state() lists each chart's).
 */
export function renderGrid(root,cells,options={},render){
  const list=(Array.isArray(cells)?cells:[]).slice(0,MOST_CELLS),{sync=true,width,height,...shared}=options||{};
  const W=Math.max(200,Math.round(Number(width)||Number(root?.clientWidth)||640)),shape=gridShape(list.length,W);
  const cellWidth=Math.floor((W-GAP*(shape.columns-1))/shape.columns);
  const cellHeight=finiteHeight(height)?Math.floor((Number(height)-GAP*(shape.rows-1))/shape.rows):undefined;
  const container=html('div',`pc-chart-cells pc-chart-cells-${shape.columns}`);
  root.replaceChildren(container);
  const charts=[];let following=false;
  const follow=from=>t=>{
    if(!sync||following)return;following=true;
    try{for(const chart of charts)if(chart!==charts[from])chart.inspect(t);}finally{following=false;}
  };
  list.forEach((cell,i)=>{
    const box=html('div','pc-chart-cell',container),own=cell?.options||{},heard=own.onCrosshair??shared.onCrosshair;
    charts.push(render(box,cell?.description,cell?.data,{...shared,...own,width:cellWidth,...(cellHeight?{height:cellHeight}:{}),
      onCrosshair:t=>{follow(i)(t);if(typeof heard==='function')heard(t);}}));
  });
  return {
    charts,
    dispose(){for(const chart of charts.splice(0))chart.dispose();root.replaceChildren();},
    state(){return charts.map(chart=>chart.state());},
  };
}
const finiteHeight=value=>Number.isFinite(Number(value))&&Number(value)>0;
