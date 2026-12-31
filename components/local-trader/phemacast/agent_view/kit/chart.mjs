/**
 * Generic time-series charts for Phemacast agent views ("phemacast:chart/1").
 *
 * Draws stacked panels that share one time axis, each with a left and an optional right value axis, bands, a legend,
 * a crosshair readout and each series' latest value on its axis. A `candles` series draws open, high, low and close
 * (its y field) as candlesticks; rising candles are red where the viewer's locale reads them so (Chinese, Japanese,
 * Korean) and green elsewhere. A viewer zooms the time axis with the wheel, a trackpad or two-finger pinch, + and -,
 * pans it by dragging or with the arrow keys, Home and End, and the value axes fit what is in view, on a log scale
 * when asked. Drawing tools (chart-drawings.mjs) add trend lines, horizontal lines, rectangles and Fibonacci
 * retracements, which the container keeps through `onDrawings`. An `area` series fills between its line and its base,
 * a `labels` series marks points with a short text (chart-series.mjs), a `percent` or `indexed` panel shows each series
 * against its first value in view, and a view may put its own controls at the start of the toolbar (chart-bar.mjs).
 * Dependency-free; it only uses DOM calls the confined view runtime provides (chart-dom.mjs, getScreenCTM, clientWidth,
 * focus). Colors come from chart.css through class names, never inline values.
 */
import {PANEL_HEIGHTS,DAY,HOUR,MINUTE,finite,round,niceTicks,spacedLabels,linearScale,logScale,logTicks,logExtent,timeTicks,seriesPoints,
  risesRed,nearestIndex,extent,valueFormatter,dateFormatter,zoneOffsets,visibleRange,smallestGap,clampView,zoomView,panView,
  movedView,barAxis,axisScale,barTicks,lowerBound} from './chart-math.mjs';
import {cleanDrawings,drawingShape,hitDrawing,movedDrawing,drawingId,completed,ANCHORS,MOST_DRAWINGS,cleanGuides,guideShape} from './chart-drawings.mjs';
import {SERIES_KINDS,RELATIVE,relativeTo,relativeSpan,panelFormats,readoutText,textMark,paintSeries,seriesDrawing,paintOrigin} from './chart-series.mjs';
import {canvasOffered,pathFrame,drawFrames,PATH_LIMITS} from './chart-canvas.mjs';
import {cleanBar,cleanPicks,drawToolbar,kitWords,TOOLS,STYLES} from './chart-bar.mjs';
import {replayOf,cutData,replayTimes,nextTime,nextSpeed} from './chart-replay.mjs';
import {renderGrid as grid} from './chart-grid.mjs';
import {html,svg as node,set,say as write,pointerAt} from './chart-dom.mjs';
import {nextStyle,editHistory,snapPoint,typed,stretched,stretchBy,textBox} from './chart-edit.mjs';
import {drawPanel,READOUT,TAG} from './chart-panel.mjs';
export {watchSize} from './chart-dom.mjs';
export {PANEL_HEIGHTS,niceTicks,linearScale,logScale,logTicks,logExtent,timeTicks,seriesPoints,thinCandles,thinPoints,risesRed,
  nearestIndex,extent,tickFormatter,valueFormatter,clampView,zoomView,panView,movedView,toneOf,barAxis,axisScale,barTicks} from './chart-math.mjs';
export {cleanDrawings,drawingShape,hitDrawing,movedDrawing,DRAWING_TOOLS,FIB_LEVELS,MOST_DRAWINGS,cleanGuides,guideShape,MOST_GUIDES} from './chart-drawings.mjs';
export {SERIES_KINDS,RELATIVE,MOST_LABELS,LABEL_CHARS,relativeTo,relativeSpan,panelFormats,areaPaths,pointAt,textMark} from './chart-series.mjs';
export {cleanBar,foldPlan,foldSteps,KIT_WORDS} from './chart-bar.mjs';
export {STYLE_COLORS,LINES,WIDTHS,TEXT_CHARS,cleanStyle,nextStyle,snapPoint,stretched,editHistory} from './chart-edit.mjs';
export {PATH_LIMITS,pathFrame} from './chart-canvas.mjs';
export {REPLAY_SPEEDS,replayOf,cutData,replayTimes,nextTime} from './chart-replay.mjs';
export {gridShape,MOST_CELLS,LEAST_CELL} from './chart-grid.mjs';
export const renderGrid=(root,cells,options={})=>grid(root,cells,options,renderChart);  // two to four charts, linked
export const CHART_FORMAT='phemacast:chart/1';
const COLORS=8,CHAR_WIDTH=6.4,MIN_PLOT=60,LEGEND_ROOM=26,TOP_ROOM=26,LEAST_BARS=10,DRAG=4,TICK_ROOM=28;
const SYMBOL_CHARS=20;

const valuesOf=s=>s.kind==='candles'?s.points.flatMap(p=>[p.h,p.l]):s.points.map(p=>p.y);

/**
 * Clears `root` and draws every panel of a validated chart description. `data` maps dataset ids to row arrays.
 * Options: locale, timezone, width, height, messages (translations by English text; else KIT_WORDS), zoom and drawing (false turns
 * them off over the description), drawings and onDrawings(list) (the viewer's drawings, kept by the container),
 * drawingNote (said beside the tools while there are drawings), empty (dataset id → what a panel drawing only that
 * dataset says when it has no points, such as why it could not be read; "No data" otherwise) and state (a previous
 * chart's state(), to keep the viewer's span, scales and tool across a redraw) and bar (the view's own toolbar
 * controls, chart-bar.mjs). Rows whose every time is a UTC midnight are dates, whatever `timezone` says. canvas: false
 * keeps SVG where a host offers a canvas (chart-canvas.mjs); onEdge({side, first}) is called once when the viewer moves
 * to the earliest time drawn (to read older rows); onCrosshair(t) when the crosshair moves to another time, null when it
 * hides; replay ({at, playing, speed}, chart-replay.mjs) draws the chart as it stood at `at`, and onReplay(replay|null)
 * reports a viewer's change to it; onSymbol(text) offers a symbol box the viewer types into on a focused chart, Enter
 * switching to it; onTool(key) is told the drawing tool the viewer picks ('select' once it is put away, as after a drawing is placed). Drawings may be restyled, undone and redone, and snapped by a magnet (chart-edit.mjs); picks (chart-bar.mjs cleanPicks) are the view's buttons for the chosen drawing; guides (chart-drawings.mjs cleanGuides) dashed lines it shows, which nobody moves and which widen no scale.
 * Returns {dispose(), state(), drawings(), inspect(t), replay(r), replaying(), moved(span, move), closeMenu()} (inspect shows the crosshair at t, null hides it; replay(r) starts, moves or ends a replay; moved: movedView; closeMenu shuts ✎ or ⋯). Bars are
 * spaced evenly unless the description's spacing is 'time' (chart_spec.py); times stay ms in drawings, state and callbacks.
 */
export function renderChart(root,description,data,options={},into=null){  // into: the handle a redraw keeps
  const full=data,replay=replayOf(options?.replay);if(replay)data=cutData(description,data,replay.at);
  const {locale='en',timezone='UTC',width,height,messages={},state:before,onDrawings,drawingNote,empty:emptyText}=options||{};
  const W=Math.max(200,Math.round(Number(width)||Number(root?.clientWidth)||640)),narrow=W<480,count=narrow?3:5;
  const own=kitWords(locale),say=key=>typeof messages?.[key]==='string'&&messages[key]?messages[key]:own?.[key]||key,valueLabel=valueFormatter(locale),ohlc=['O','H','L','C'].map(say);
  const zoomOn=description?.zoom!==false&&options?.zoom!==false,drawOn=description?.drawing!==false&&options?.drawing!==false;
  const panels=(Array.isArray(description?.panels)?description.panels:[]).map((spec,index)=>{
    const relative=spec?.scale==='percent'||spec?.scale==='indexed'?spec.scale:null;
    const series=(Array.isArray(spec?.series)?spec.series:[]).map((s,i)=>{
      const points=seriesPoints(data?.[s.dataset],s);
      return {...s,kind:SERIES_KINDS.includes(s.kind)?s.kind:'line',axis:s.axis==='right'?'right':'left',color:i%COLORS,points,xs:points.map(p=>p.x),
        level:typeof s.base==='number'&&finite(s.base)?s.base:0,to:value=>value};
    });
    const used={left:series.some(s=>s.axis==='left'&&s.points.length),right:series.some(s=>s.axis==='right'&&s.points.length)};
    const logOK=Object.fromEntries(['left','right'].map(side=>{const own=series.filter(s=>s.axis===side&&s.points.length);
      return [side,!relative&&!!own.length&&!own.some(s=>s.kind==='bars'||s.kind==='area'&&!(s.level>0))&&own.every(s=>valuesOf(s).every(v=>v>0))];}));
    return {spec,id:String(spec?.id??index),series,used,logOK,relative,f:panelFormats(relative,locale,valueLabel),main:used.left?'left':'right',plot:PANEL_HEIGHTS[spec?.height]||PANEL_HEIGHTS.medium,
      empty:series.every(s=>!s.points.length),price:series.some(s=>s.kind==='candles'),
      bands:(Array.isArray(spec?.bands)?spec.bands:[]).filter(b=>b&&(finite(b.value)||finite(b.from)&&finite(b.to)))};
  });
  if(panels.length&&!panels.some(p=>p.price))panels[0].price=true;const guides=cleanGuides(options?.guides),picks=drawOn?cleanPicks(options?.picks):[];for(const p of panels)p.guides=guides.filter(g=>g.panel===p.id);  // the log button switches the price panels
  for(const p of panels){p.bandSide=p.used.left?'left':p.used.right?'right':null;p.log=!p.relative&&(before?.log?.[p.id]??p.spec?.scale==='log');
    const k=Number(before?.stretch?.[p.id]);p.stretch=finite(k)&&k>0?k:1;}
  const bar=cleanBar(options?.bar),hasBar=bar.groups.length+bar.buttons.length>0,tools=zoomOn||drawOn,hasTop=tools||hasBar||!!description?.title;
  const canvasOn=canvasOffered(options);let refused=false;

  // Fit a given height: every panel keeps its share (short, medium, tall), never below MIN_PLOT pixels.
  if(finite(Number(height))&&Number(height)>0&&panels.length){
    const fixed=(hasTop?TOP_ROOM:0)+panels.reduce((sum,p,i)=>sum+READOUT+2+(i===panels.length-1?22:6)+LEGEND_ROOM,0);
    const base=panels.reduce((sum,p)=>sum+p.plot,0),scale=Math.max(0.2,Math.min(2,(Number(height)-fixed)/base));
    for(const p of panels)p.plot=Math.max(MIN_PLOT,Math.round(p.plot*scale));
  }

  // One time domain for every panel; bars get half a slot of room at each end.
  const xs=[...new Set(panels.flatMap(p=>p.series.flatMap(s=>s.xs)))].sort((a,b)=>a-b),hasX=xs.length>0;
  let x0=xs[0],x1=xs[xs.length-1],barGap=Infinity;
  for(const p of panels)for(const s of p.series)if(s.kind==='bars'||s.kind==='candles')barGap=Math.min(barGap,smallestGap(s.xs));
  if(hasX&&x0===x1){x0-=HOUR;x1+=HOUR;}else if(hasX&&finite(barGap)){x0-=barGap/2;x1+=barGap/2;}
  // Bars spaced evenly (no room for weekends, holidays or nights) or by time; the span in view is ms, moved in axis positions.
  const spacing=description?.spacing==='bars'||description?.spacing==='time'?description.spacing
    :panels.some(p=>p.series.some(s=>s.kind==='candles'||s.kind==='bars'))?'bars':'time';
  const axis=barAxis(xs,spacing==='bars'),U=([a,b])=>[axis.at(a),axis.at(b)],T=([a,b])=>[axis.time(a),axis.time(b)];
  if(axis.even){x0=axis.time(-.5);x1=axis.time(xs.length-.5);}
  const gap=smallestGap(xs),limits={full:hasX?U([x0,x1]):[0,1],least:axis.even?LEAST_BARS:finite(gap)?LEAST_BARS*gap:0};
  const clampT=span=>T(clampView(U(span),limits)),zoomT=(span,factor,anchor)=>T(zoomView(U(span),factor,axis.at(anchor),limits));
  const panT=(span,pixels)=>{const [a,b]=U(span);return T(panView([a,b],pixels*(b-a)/plotWidth,limits));};
  const bars=Number(description?.initialBars),opening=hasX&&Number.isInteger(bars)&&bars>0&&xs.length>bars
    ?clampT([axis.even?axis.time(xs.length-bars-.5):xs[xs.length-bars]-(finite(barGap)?barGap/2:0),x1]):T(limits.full);
  let view=opening;
  if(hasX&&!before?.bare&&Array.isArray(before?.view)&&before.view.every(finite)&&before.view[1]>before.view[0]){
    const [a,b]=U(before.view),span=before.bars>0?before.bars:b-a,end=axis.at(x1);view=before.atEnd?T(clampView([end-span,end],limits)):clampT(before.view);
  }

  // Each axis is as wide as its widest label over all the data, so a pan never shifts the plot. A short panel has as
  // many value ticks as fit its height, so their labels never crowd.
  const ticksOf=p=>Math.max(2,Math.min(count,Math.floor(p.plot/TICK_ROOM)));
  const widest=side=>Math.max(0,...panels.filter(p=>p.used[side]).flatMap(p=>{
    const own=p.series.filter(s=>s.axis===side),raw=own.flatMap(valuesOf),values=p.relative?relativeSpan(p.relative,raw):raw;
    const domain=extent([...values,...own.filter(s=>s.kind==='area').map(s=>s.level)],side===p.bandSide?p.bands:[]);
    const ticks=niceTicks(domain[0],domain[1],ticksOf(p)),labels=ticks.map(p.f.tick(ticks));
    if(p.logOK[side]){const range=logExtent(values),logs=logTicks(range[0],range[1],ticksOf(p));labels.push(...logs.map(p.f.tick(logs)));}
    const tags=p.relative?values.map(p.f.value):own.filter(s=>s.points.length&&s.kind!=='labels').map(s=>valueLabel(s.points[s.points.length-1].y));
    return [...labels,...tags].map(label=>label.length);
  }));
  const left=Math.max(16,Math.ceil(widest('left')*CHAR_WIDTH)+10),right=widest('right')?Math.ceil(widest('right')*CHAR_WIDTH)+10:16;
  // Dates (rows of 2026-12-02, read as UTC midnights) carry no time zone: their ticks, labels and readout stay in UTC,
  // or a reader east of UTC sees 08:00 on every daily bar and one west of it the day before.
  const zone=hasX&&xs.every(t=>t%DAY===0)?'UTC':timezone;
  const plotWidth=W-left-right,offset=zoneOffsets(zone),formats=new Map();
  const dates=(key,shape)=>formats.get(key)||formats.set(key,dateFormatter(locale,zone,shape)).get(key);
  const start=hasX?offset(xs[0]):0,dateOnly=hasX&&xs.every(t=>{const r=((t+start)%DAY+DAY)%DAY;return r===0||r===HOUR||r===DAY-HOUR;});
  const timeLabel=dateFormatter(locale,zone,{year:'numeric',month:'short',day:'numeric',...(dateOnly?{}:{hour:'2-digit',minute:'2-digit'})});

  const container=html('div','pc-chart'+(narrow?' pc-chart-narrow':'')+(risesRed(locale)?' pc-chart-rises-red':''));
  const listeners=[],listen=(target,type,fn)=>{target.addEventListener(type,fn);listeners.push([target,type,fn]);};
  let tool='select',selected=null,drawings=drawOn?cleanDrawings(options?.drawings):[],note=null,logButton=null,toolbar=null;
  let drag=null,making=null,magnet=before?.magnet===true,editing=null,symbol=null,symbolBox=null,buttons=new Map(),selects=[];
  const history=options?.history||into?.history||editHistory();  // a container's own keeps undo across redraws
  const drop=target=>{for(let i=listeners.length-1;i>=0;i--)if(listeners[i][0]===target){const [t,type,fn]=listeners.splice(i,1)[0];t.removeEventListener(type,fn);}};
  if(hasTop){
    const top=html('div','pc-chart-top',container);
    if(description?.title)html('div','pc-chart-title',top,description.title);
    if(tools||hasBar){  // one row: what would not fit folds into the toolbar's menu, ✎ or ⋯ (chart-bar.mjs drawToolbar)
      const hasLog=tools&&panels.some(p=>p.price&&p.logOK[p.main]),nav=[];
      if(zoomOn)nav.push(['reset','⟲','Reset view','reset'],...(replay?[['play',replay.playing?'⏸':'⏵',replay.playing?'Pause':'Play','replay'],
        ['next','⏭','Next bar','replay'],['speed',replay.speed+'×','Replay speed','replay'],['stop','■','Stop replay','replay']]:[['replay','⏮','Bar replay','replay']]));
      if(hasLog)nav.push(['log','log','Log scale','log']);
      const draw=drawOn?[...TOOLS.map(([k,label,title])=>[k,label,title,k!=='select']),['delete','✕','Delete drawing'],...STYLES,['magnet','⌖','Magnet'],['undo','↶','Undo'],['redo','↷','Redo'],...picks.map(t=>[t.key,t.label,t.title,true,true])]:[];  // a view's picks last, so one showing moves no other button, in the row
      toolbar=drawToolbar(top,container,{width:W,bar,narrow,listen,drop,say,nav,draw,note:drawOn?drawingNote:null,open:before?.tools===true,onClick:key=>act(key)});
    }
  }
  // A text drawing is typed in a box over it (chart-edit.mjs textBox): Enter or leaving it keeps the text, Escape undoes.
  const textAt=(id,text)=>{drawings=drawings.map(item=>item.id===id&&item.text!==text?{...item,text}:item);};
  const box=textBox(container,{listen,drop,say,onText:text=>{if(editing){textAt(editing,text);later();}},onLeave:()=>endEdit()});
  // What a kit button does (the view's own buttons call back to it, chart-bar.mjs).
  const act=key=>({reset:()=>{view=opening;for(const p of panels)p.stretch=1;paint();},play:()=>again({...replay,playing:!replay.playing}),next:()=>step(),
    speed:()=>again({...replay,speed:nextSpeed(replay.speed)}),stop:()=>again(null),replay:()=>choose(tool==='replay'?'select':'replay'),delete:()=>remove(),
    log:()=>{const on=!panels.filter(p=>p.price&&p.logOK[p.main]).every(p=>p.log);for(const p of panels)if(p.price&&!p.relative)p.log=on;paint();},  // a relative panel keeps its scale
    magnet:()=>{magnet=!magnet;paint();},undo:()=>back(true),redo:()=>back(false),color:()=>restyle(key),line:()=>restyle(key),width:()=>restyle(key)}[key]
    ||(picks.some(t=>t.key===key)?()=>{const t=picks.find(i=>i.key===key),d=drawings.find(i=>i.id===selected);if(d&&t.types.includes(d.type))try{t.onClick(cleanDrawings([d])[0]);}catch{}}:null)||(()=>choose(key)))();
  const views=panels.map((p,index)=>drawPanel(p,index===panels.length-1,{container,canvasOn,W,left,right,plotWidth,description,emptyText,say,valueLabel}));
  if(tools)container.setAttribute('tabindex','0');
  root.replaceChildren(container);
  if(toolbar){({buttons,selects,note}=toolbar.fit());logButton=buttons.get('log')||null;}  // measured on the page, the first way that fits its row

  // One frame: the value axes fit what is in view, then everything is placed for the current span.
  let x=axisScale(axis,view,[left,W-right]),pending=false,noteShown=null;
  const sideScale=(p,side)=>{
    const own=p.series.filter(s=>s.axis===side&&s.points.length&&s.to),values=[];
    for(const s of own){const [first,last]=visibleRange(s.xs,view),to=s.to;
      for(let i=first;i<=last;i++){const pt=s.points[i];if(pt.x<view[0]||pt.x>view[1])continue;if(s.kind==='candles')values.push(to(pt.h),to(pt.l));else values.push(to(pt.y));}}
    if(!values.length)for(const s of own)values.push(...valuesOf(s).map(s.to));
    if(own.some(s=>s.kind==='bars'))values.push(0);
    for(const s of own)if(s.kind==='area')values.push(s.level);
    const bands=side===p.bandSide?p.bands:[],log=p.log&&p.logOK[side],domain=stretched(log?logExtent(values,bands):extent(values,bands),p.stretch,log);
    const ticks=log?logTicks(domain[0],domain[1],ticksOf(p)):niceTicks(domain[0],domain[1],ticksOf(p));
    return {ticks,labels:ticks.map(p.f.tick(ticks)),scale:(log?logScale:linearScale)(domain,[p.bottom,p.top])};
  };
  const paint=()=>{
    pending=false;if(!hasX)return;
    x=axisScale(axis,view,[left,W-right]);
    const span=view[1]-view[0],even=axis.even&&barTicks(xs,lowerBound(xs,view[0]),lowerBound(xs,view[1]+1e-9)-1,count,offset);
    const ticks=even?even.ticks:timeTicks(view[0],view[1],count,offset),step=even?even.step||span:ticks.length>1?ticks[1]-ticks[0]:span;
    const xLabel=span>=2*DAY?(step>=28*DAY?dates('month',{year:'numeric',month:'short'}):dates('day',{month:'short',day:'numeric'}))
      :step<MINUTE?dates('second',{hour:'2-digit',minute:'2-digit',second:'2-digit'}):dates('minute',{hour:'2-digit',minute:'2-digit'});
    const frames=[],budget={chars:PATH_LIMITS.chars};
    for(const v of views){
      const p=v.p,sides={};
      if(p.relative)for(const s of p.series)s.to=relativeTo(p.relative,s,view);  // each series against its first value in view
      for(const side of ['left','right'])if(p.used[side])sides[side]=sideScale(p,side);
      v.scales=Object.fromEntries(Object.entries(sides).map(([side,s])=>[side,s.scale]));
      let grid=ticks.map(t=>`M${round(x(t))},${p.top}V${p.bottom}`).join('');
      if(sides[p.main])for(const t of sides[p.main].ticks)grid+=`M${left},${round(sides[p.main].scale(t))}H${W-right}`;
      set(v.grid,'d',v.canvas?'M0,0':grid||'M0,0');
      // Each series' latest value on its axis, pushed apart so the tags never overlap; a tick label under one is left out.
      const tags=[];
      for(const {s} of v.series){if(s.kind==='labels'||!s.to)continue;const y=v.scales[s.axis],pt=s.points[s.points.length-1],at=y(s.to(pt.y));
        if(at>=p.top-1&&at<=p.bottom+1)tags.push({side:s.axis,y:at,text:p.f.value(s.to(pt.y)),
          cls:'pc-chart-last '+(s.kind==='candles'?'pc-chart-last-'+(pt.y>pt.o?'rise':pt.y<pt.o?'fall':'flat'):'pc-chart-c'+s.color)});}
      for(const side of ['left','right']){const own=tags.filter(t=>t.side===side).sort((a,b)=>a.y-b.y);
        for(let i=1;i<own.length;i++)own[i].y=Math.max(own[i].y,own[i-1].y+TAG);}
      const labels=[],covered=(side,y)=>tags.some(tag=>tag.side===side&&Math.abs(tag.y-y)<TAG-2);
      for(const side of ['left','right'])sides[side]?.ticks.forEach((t,i)=>{const at=sides[side].scale(t);
        if(!covered(side,at))labels.push({x:side==='left'?left-6:W-right+6,y:round(at+4),'text-anchor':side==='left'?'end':'start',text:sides[side].labels[i]});});
      if(v.last)labels.push(...spacedLabels(ticks.map(t=>{const at=x(t);return {x:round(at),y:p.bottom+15,'text-anchor':at>W-right-28?'end':at<left+28?'start':'middle',text:xLabel(t)};})));
      v.labels(labels);
      const bandScale=v.scales[p.bandSide];
      for(const {band,line,rect,label} of v.bands){
        if(line){const y=round(bandScale(band.value));set(line,'y1',y);set(line,'y2',y);if(label)set(label,'y',y-3);}
        else{const y=bandScale(Math.max(band.from,band.to)),y2=bandScale(Math.min(band.from,band.to));
          set(rect,'y',round(y));set(rect,'height',round(Math.max(1,y2-y)));if(label)set(label,'y',round(y+11));}
      }
      if(v.origin)paintOrigin(v.origin,v.scales[p.main],RELATIVE[p.relative],[left,W-right,p.top,p.bottom]);
      v.texts=[];if(v.canvas)frames.push(pathFrame(v.canvas,v.size,[left,p.top,plotWidth,p.plot],grid,v.series.flatMap(({s})=>{
        const drawing=seriesDrawing(s,x,v.scales[s.axis],view);v.texts.push(...drawing?.texts||[]);return drawing?[{color:s.color,drawing}]:[];}),budget));
      else for(const {s,shapes} of v.series)v.texts.push(...paintSeries(shapes,s,x,v.scales[s.axis],view));
      v.tags(tags);
      paintDrawings(v);const y=v.scales[p.main];v.guides(y?p.guides.flatMap(guide=>{const shape=guideShape(guide,x,y,[left,W-right]);return shape?[{guide,shape}]:[];}):[]);
    }
    if(frames.length&&!drawFrames(frames))refused=true;
    const pressed=(key,on)=>{const b=buttons.get(key);if(b)set(b,'aria-pressed',on?'true':'false');};
    if(logButton)pressed('log',panels.some(p=>p.price&&p.log&&p.logOK[p.main]));
    for(const key of [...TOOLS.map(t=>t[0]),'replay'])pressed(key,tool===key);
    pressed('magnet',magnet);
    for(const [k,on] of [['undo',history.canUndo],['redo',history.canRedo],...STYLES.map(([k])=>[k,!!selected])]){const b=buttons.get(k);if(b)set(b,'aria-disabled',on?'false':'true');}
    const type=drawings.find(d=>d.id===selected)?.type;for(const t of picks){const b=buttons.get(t.key),hidden=!type||!t.types.includes(type);if(b&&b.hidden!==hidden)b.hidden=hidden;}
    if(note&&noteShown!==drawings.length>0){noteShown=drawings.length>0;note.hidden=!noteShown;}
    for(const v of views)set(v.svg,'class','pc-chart-svg'+(tool!=='select'?' pc-chart-drawing-mode':zoomOn?' pc-chart-pannable':'')+(drag?.kind==='axis'?' pc-chart-axis-drag':''));
  };
  // The viewer reached the earliest time drawn: the container may read older rows (once per drawing).
  let edged=false;const edge=()=>{const [a,b]=U(view);if(edged||!hasX||typeof options?.onEdge!=='function'||a>limits.full[0]+(b-a)*.02)return;
    edged=true;try{options.onEdge({side:'start',first:xs[0]});}catch{}};
  const later=()=>{if(pending)return;pending=true;if(typeof setTimeout==='function')setTimeout(()=>{if(pending){paint();edge();}},0);else{paint();edge();}};
  const shapesOf=v=>drawings.map(d=>d.panel===v.p.id&&v.scales[v.p.main]?drawingShape(d,x,v.scales[v.p.main],[left,W-right],xs):null);
  const paintDrawings=v=>{const shapes=shapesOf(v);
    v.drawings(drawings.flatMap((drawing,i)=>shapes[i]?[{drawing,shape:shapes[i],selected:drawing.id===selected}]:[]),box.input?null:editing);};  // the box shows its own caret
  paint();
  if(refused){for(const [target,type,fn] of listeners.splice(0))target.removeEventListener(type,fn);return renderChart(root,description,full,{...options,canvas:false},into);}

  // Crosshair: the nearest shared time on every panel, with each series' value there, and the level under the pointer.
  // On a label's text it goes to that label's time (textMark), except while a tool places a point where the pointer is.
  let active=-1,shown=false;
  const crosshair=t=>{if(typeof options?.onCrosshair==='function')try{options.onCrosshair(t);}catch{}};
  const hide=(quiet)=>{if(!shown)return;shown=false;active=-1;for(const v of views)set(v.cross,'visibility','hidden');if(quiet!==true)crosshair(null);};
  const inspect=(v,at,quiet)=>{
    if(!hasX||!finite(at.x))return;
    const mark=tool==='select'?textMark(v.texts,at.x,at.y):null,i=nearestIndex(xs,mark??x.invert(Math.min(W-right,Math.max(left,at.x))));
    if(i!==active){
      active=i;const t=xs[i],cx=round(x(t)),label=timeLabel(t);if(quiet!==true)crosshair(t);
      for(const w of views){
        set(w.line,'x1',cx);set(w.line,'x2',cx);write(w.time,label);
        for(const row of w.rows){
          const {point,text}=readoutText(row.s,t,w.p.f.value,valueLabel,!!w.p.relative,ohlc),y=w.scales[row.s.axis];
          write(row.key,text?'●':'');write(row.value,text);
          if(point&&y&&point.x>=view[0]&&point.x<=view[1]){set(row.dot,'cx',round(x(point.x)));set(row.dot,'cy',round(y(row.s.to(point.y))));set(row.dot,'visibility','inherit');}
          else set(row.dot,'visibility','hidden');
        }
      }
    }
    for(const w of views){const inside=w===v&&at.y>=w.p.top&&at.y<=w.p.bottom;set(w.level,'visibility',inside?'inherit':'hidden');
      if(inside){set(w.level,'y1',round(at.y));set(w.level,'y2',round(at.y));}}
    if(!shown){shown=true;for(const w of views)set(w.cross,'visibility','visible');}
  };

  // Navigation and drawing: one drag at a time, read on the panel where it started.
  const touches=new Map();
  const timeAt=px=>x.invert(px),valueAt=(v,py)=>v.scales[v.p.main]?.invert(py);
  const changed=()=>{if(typeof onDrawings==='function')try{onDrawings(cleanDrawings(drawings));}catch{}};  // whole ms, ten digits
  function choose(key){if(making){drawings=drawings.filter(d=>d!==making.drawing);making=null;}tool=key;if(key!=='select')selected=null;paint();try{options?.onTool?.(key);}catch{}}
  function remove(){if(!selected)return;history.record(drawings);drawings=drawings.filter(d=>d.id!==selected);selected=null;paint();changed();}
  // A drawing's style, undo and redo, and the magnet: a point snaps to the nearest bar's open, high, low or close.
  function restyle(part){const d=drawings.find(d=>d.id===selected);if(!d)return;history.record(drawings);const {style:_,...rest}=d,style=nextStyle(d.style,part);
    drawings=drawings.map(item=>item===d?(style?{...rest,style}:rest):item);paint();changed();}
  function back(undo){if(making)return;const list=undo?history.undo(drawings):history.redo(drawings);if(!list)return;
    box.close();drawings=cleanDrawings(list);selected=null;editing=null;paint();changed();}
  const snap=(v,px,py)=>{const y=v.scales[v.p.main],own=v.p.series.filter(s=>s.axis===v.p.main&&s.points.length&&s.kind!=='labels');
    const s=magnet&&y&&!v.p.relative&&(own.find(s=>s.kind==='candles')||own[0]),at=s&&snapPoint(s.points,s.xs,x,y,px,py);return at||[timeAt(px),valueAt(v,py)];};
  const startEdit=id=>{
    const d=drawings.find(item=>item.id===id);if(!d)return;editing=id;
    const v=views.find(w=>w.p.id===d.panel),y=v?.scales[v.p.main],shape=y?drawingShape(d,x,y,[left,W-right],xs):null;
    const [ax,ay]=shape?.label?[shape.label.x,shape.label.y]:[left+8,(v?.p.top??0)+20],at=Math.min(ax-4,W-right-80);let k=1,dx=0,dy=0;  // the panel's place and scale
    try{const c=container.getBoundingClientRect?.(),b=v?.svg.getBoundingClientRect?.();if(c&&b&&b.width>0&&finite(b.left-c.left)){k=b.width/W;dx=b.left-c.left;dy=b.top-c.top;}}catch{}
    box.open(d.text,{left:dx+at*k,top:dy+(ay-15)*k,width:Math.max(80,Math.min(200,(W-right-at)*k))});paint();
  };
  function endEdit(cancel=false){const open=box.text()!==null;if(open&&editing)textAt(editing,cancel?box.before:box.text());box.close();
    const d=drawings.find(d=>d.id===editing);editing=null;if(d&&!d.text){drawings=drawings.filter(item=>item!==d);selected=null;}paint();changed();if(open)container.focus?.();}
  const finish=()=>{const done=completed(making.drawing,making.v.scales[making.v.p.main]);drawings=drawings.map(d=>d===making.drawing?done:d);
    selected=done.id;making=null;tool='select';paint();changed();try{options?.onTool?.('select');}catch{}if(done.type==='text')startEdit(done.id);};
  const inPlot=(v,at)=>at.x>=left&&at.x<=W-right&&at.y>=v.p.top&&at.y<=v.p.bottom;
  const down=(v,event)=>{
    container.focus?.();if(editing)endEdit();
    if(!hasX||event.button>0)return;
    const at=pointerAt(v.svg,event,W);
    if(event.pointerType==='touch'){touches.set(event.pointerId,at.x);
      if(touches.size===2&&zoomOn){const [a,b]=[...touches.values()];drag={kind:'pinch',v,distance:Math.abs(a-b)||1,from:view,anchor:timeAt((a+b)/2)};hide();return;}}
    if(zoomOn&&(at.x<left||at.x>W-right)&&at.y>=v.p.top&&at.y<=v.p.bottom){drag={kind:'axis',v,from:at,k:v.p.stretch};hide();return;}  // stretch the value axis
    if(!inPlot(v,at))return;
    if(tool==='replay'){again({at:timeAt(at.x),playing:false,speed:replay?.speed});return;}
    if(drawOn&&tool!=='select'){
      if(making){const end=pointerAt(making.v.svg,event,W),point=snap(making.v,end.x,end.y);
        if(finite(point[1]))making.drawing.points[1]=point;finish();return;}
      const point=snap(v,at.x,at.y);
      if(!finite(point[1])||drawings.length>=MOST_DRAWINGS)return;
      const drawing={id:drawingId(),type:tool,panel:v.p.id,points:ANCHORS[tool]===1?[point]:[point,[...point]]};
      history.record(drawings);drawings=[...drawings,drawing];making={drawing,v,from:at};
      if(ANCHORS[tool]===1){finish();return;}
      drag={kind:'make',v};paint();return;
    }
    const hit=drawOn&&hitDrawing(shapesOf(v),at.x,at.y);
    if(hit){const drawing=drawings[hit.index];selected=drawing.id;drag={kind:'move',v,from:at,drawing,handle:hit.handle,moved:false};hide();paint();return;}
    if(selected){selected=null;paint();}
    if(zoomOn){drag={kind:'pan',v,from:at,view};hide();}
  };
  const move=(v,event)=>{
    const at=pointerAt((drag||making)?.v?.svg||v.svg,event,W);
    if(drag?.kind==='pinch'){if(touches.has(event.pointerId))touches.set(event.pointerId,at.x);const [a,b]=[...touches.values()];
      view=zoomT(drag.from,drag.distance/(Math.abs(a-b)||1),drag.anchor);later();return;}
    if(drag?.kind==='pan'){view=panT(drag.view,-(at.x-drag.from.x));later();return;}
    if(drag?.kind==='axis'){drag.v.p.stretch=stretchBy(drag.k,at.y-drag.from.y);later();return;}
    if(drag?.kind==='move'){
      const y=drag.v.scales[drag.v.p.main];if(!y)return;if(!drag.moved)history.record(drawings);drag.moved=true;
      const next=movedDrawing(drag.drawing,at.x-drag.from.x,at.y-drag.from.y,x,y,drag.handle);
      if(magnet&&drag.handle>=0){const point=snap(drag.v,at.x,at.y);if(finite(point[1]))next.points[drag.handle]=point;}
      drawings=drawings.map(d=>d.id===next.id?next:d);later();return;
    }
    if(making&&making.drawing.points.length>1){const point=snap(making.v,at.x,at.y);
      if(finite(point[1])){making.drawing.points[1]=point;drawings=[...drawings];later();}return;}
    inspect(v,at);
  };
  const up=(v,event)=>{
    touches.delete(event?.pointerId);
    if(drag?.kind==='make'&&making){const at=pointerAt(making.v.svg,event,W);
      if(Math.hypot(at.x-making.from.x,at.y-making.from.y)>DRAG)finish();}  // a click without a drag waits for the second click
    else if(drag?.kind==='move'&&drag.moved){drag=null;paint();changed();}
    else if(drag?.kind==='axis'){drag=null;paint();}
    drag=null;
  };
  const wheel=(v,event)=>{
    if(!hasX)return;
    const at=pointerAt(v.svg,event,W),unit=event.deltaMode===1?16:event.deltaMode===2?plotWidth:1,dx=(event.deltaX||0)*unit,dy=(event.deltaY||0)*unit;
    if(!event.ctrlKey&&Math.abs(dx)>Math.abs(dy))view=panT(view,dx);
    else view=zoomT(view,Math.exp(dy*(event.ctrlKey?.01:.0015)),timeAt(Math.min(W-right,Math.max(left,at.x))));
    hide();later();
  };
  const key=event=>{
    // A dropdown's arrows are its own, and the text box's keys are its own but Enter (keep) and Escape (put back).
    const tag=selects.length||box.made?String(event?.target?.tagName||''):'';if(/^select$/i.test(tag))return;
    if(/^input$/i.test(tag)||box.input&&event?.target===box.input){if(box.input&&/^(Enter|Escape)$/.test(event.key))endEdit(event.key==='Escape');return;}
    const [a,b]=U(view),span=b-a,middle=axis.time((a+b)/2),k=event.key,command=event.ctrlKey||event.metaKey,done=()=>event.preventDefault?.();
    if(editing){const d=drawings.find(d=>d.id===editing);if(k==='Enter'||k==='Escape'||!d)endEdit(k==='Escape');  // typing a text drawing
      else{const text=typed(d.text,k);if(text===null)return;drawings=drawings.map(item=>item===d?{...d,text}:item);
        box.set(text);paint();}done();return;}
    if(symbol!==null){  // typing a symbol: Enter switches to it
      if(k==='Enter'||k==='Escape'){const chosen=symbol;symbol=null;symbolBox?.remove?.();if(k==='Enter'&&chosen)try{options.onSymbol(chosen);}catch{}}
      else{const text=typed(symbol,k);if(text!==null&&Array.from(text).length<=SYMBOL_CHARS){symbol=text.toUpperCase();write(symbolBox,symbol);}}done();return;}
    if(typeof options?.onSymbol==='function'&&!command&&!event.altKey&&/^[A-Za-z0-9]$/.test(k)){symbol=k.toUpperCase();
      symbolBox=html('div','pc-chart-symbol',container,symbol);symbolBox.setAttribute('role','status');done();return;}
    if(command&&/^[zy]$/i.test(k)){back(k.toLowerCase()==='z'&&!event.shiftKey);done();return;}
    if(k==='Enter'&&drawings.find(d=>d.id===selected)?.type==='text'){history.record(drawings);startEdit(selected);done();return;}
    if(zoomOn&&k==='ArrowLeft')view=panT(view,-plotWidth/8);else if(zoomOn&&k==='ArrowRight')view=panT(view,plotWidth/8);
    else if(zoomOn&&k==='Home')view=T(clampView([limits.full[0],limits.full[0]+span],limits));
    else if(zoomOn&&k==='End')view=T(clampView([limits.full[1]-span,limits.full[1]],limits));
    else if(zoomOn&&(k==='+'||k==='='))view=zoomT(view,1/1.25,middle);
    else if(zoomOn&&(k==='-'||k==='_'))view=zoomT(view,1.25,middle);
    else if(k==='Escape'){if(toolbar?.menu&&toolbar.open)toolbar.show(false);else if(making||tool!=='select')choose('select');else if(selected){selected=null;paint();}return;}
    else if(k==='Delete'||k==='Backspace'){remove();return;}
    else return;
    hide();later();
  };
  for(const v of views){
    // Two clicks on a value axis within 400 ms fit it again; the confined runtime passes no dblclick (surface.mjs).
    listen(v.svg,'pointermove',event=>move(v,event));listen(v.svg,'click',event=>{const at=pointerAt(v.svg,event,W),now=Date.now();
      if(zoomOn&&(at.x<left||at.x>W-right)){if(now-(v.axisClick||0)<400){v.axisClick=0;v.p.stretch=1;paint();return;}v.axisClick=now;}
      if(!drag&&!making)inspect(v,at);});
    listen(v.svg,'pointerleave',event=>{if(drag&&drag.kind!=='make')up(v,event);hide();});
    if(zoomOn||drawOn){listen(v.svg,'pointerdown',event=>down(v,event));listen(v.svg,'pointerup',event=>up(v,event));listen(v.svg,'pointercancel',event=>{touches.clear();drag=null;});}
    if(zoomOn)listen(v.svg,'wheel',event=>wheel(v,event));
  }
  if(tools)listen(container,'keydown',key);
  // A replay redraws from every row up to its time, keeping drawings and the span's width in bars, ending at that (or the last) bar.
  let live=true;const times=replay?replayTimes(description,full):[];
  const again=next=>{if(!live)return;live=false;for(const [target,type,fn] of listeners.splice(0))target.removeEventListener(type,fn);
    const was=api.state(),drawn=api.drawings(),r=replayOf(next),[a,b]=U(view);
    renderChart(root,description,full,{...options,drawings:drawn,state:{...was,atEnd:true,...(axis.even?{bars:b-a}:{})},replay:r},api);
    if(typeof options?.onReplay==='function')try{options.onReplay(r);}catch{}};
  const step=()=>{const at=nextTime(times,replay.at);again(at===null?{...replay,playing:false}:{...replay,at});};
  if(replay?.playing&&typeof setTimeout==='function')setTimeout(()=>{if(live)step();},1000/replay.speed);
  const api=Object.assign(into||{},{history,
    replay(r){again(r);},replaying(){return replay?{...replay}:null;},moved(span,move){return hasX?movedView(Array.isArray(span)&&span.every(finite)&&span[1]>span[0]?span:view,move,axis,limits):[...view];},
    dispose(){live=false;pending=false;for(const [target,type,fn] of listeners.splice(0))target.removeEventListener(type,fn);root.replaceChildren();},
    /** What the viewer changed, to keep across a redraw: the span (and whether it ends at the latest time; with no rows the one they had, else `bare`),
     * log panels and, on a chart too narrow for them, whether the drawing tools are unfolded. */
    state(){return {...(!hasX&&!before?.bare&&Array.isArray(before?.view)?{view:[...before.view],atEnd:!!before.atEnd,...(before.bars>0?{bars:before.bars}:{})}:{view:[...view],atEnd:hasX&&view[1]>=x1-1e-6,...(hasX?{}:{bare:true})}),log:Object.fromEntries(panels.map(p=>[p.id,p.log])),stretch:Object.fromEntries(panels.map(p=>[p.id,p.stretch])),tools:!!toolbar?.open||!toolbar&&before?.tools===true,magnet};},
    drawings(){return cleanDrawings(drawings.filter(d=>d!==making?.drawing));},closeMenu(){if(toolbar?.open)toolbar.show(false);},
    inspect(t){if(t==null||!finite(Number(t))||!hasX){hide(true);return;}const at=Number(t);if(at<view[0]||at>view[1]){hide(true);return;}
      inspect(views[0],{x:x(at),y:-1},true);},
  });
  return api;
}
