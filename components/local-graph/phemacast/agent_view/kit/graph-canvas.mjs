/** The graph kit's canvas: an SVG drawing of a GraphModel, Neo4j Browser style (plan: docs/plans/graph-view.md).
 *
 * Nodes are circles coloured and sized by their label's style with their caption inside; relationships are arrows with
 * their type along them, curved apart when two nodes have several. Drag the background to pan, use the wheel (or a
 * trackpad pinch) to zoom, drag a node to pin it there, click to choose, and double-click a node to expand or collapse
 * its neighbours (the view decides how: onToggle). Keys on the canvas: + and - zoom, 0 fits, Escape clears the choice.
 *
 * It runs in the Terminal's confined frame, where every DOM call crosses into the trusted frame, so a frame of the
 * animation is two markup writes (relationships, then nodes) and events reach one listener on the SVG. Timers are
 * setTimeout only; there is no double-click event there, so two clicks on one node within DOUBLE_MS count as one.
 */
import {ForceLayout} from './graph-layout.mjs';

export const DOUBLE_MS=380;
const FRAME_MS=33;
const MAX_TEXTS=400;
const NODE_FONT={S:8,M:9.5,L:11,XL:12.5};
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const round=value=>Math.round(value*10)/10;

export function mountGraphCanvas(container,options={}){
 const o={label:'Graph',zoomIn:'Zoom in',zoomOut:'Zoom out',fit:'Fit',...options};
 const model=o.model;
 const layout=new ForceLayout(o.layout||{});
 container.innerHTML=`<div class="gv-canvas"><svg class="gv-svg" data-graph tabindex="0" role="img" aria-label="${escape(o.label)}" viewBox="-400 -300 800 600"><g data-rels></g><g data-nodes></g></svg>
<div class="gv-zoom"><button type="button" data-zoom="in" title="${escape(o.zoomIn)}" aria-label="${escape(o.zoomIn)}">+</button><button type="button" data-zoom="out" title="${escape(o.zoomOut)}" aria-label="${escape(o.zoomOut)}">−</button><button type="button" data-zoom="fit" title="${escape(o.fit)}" aria-label="${escape(o.fit)}">⤢</button></div></div>`;
 const frameBox=container.querySelector('.gv-canvas'),svg=container.querySelector('[data-graph]'),relsNode=container.querySelector('[data-rels]'),nodesNode=container.querySelector('[data-nodes]');
 const view={cx:0,cy:0,scale:1,width:800,height:600};
 let shown=[],relationships=[],timer=null,sizeTimer=null,disposed=false,moved=false,touched=false,fitted=false;
 // `busy`: the milliseconds this canvas spent laying out and drawing. The frame passes events with no time of their own,
 // so a double-click is two clicks whose gap, less the canvas's own work between them, is under DOUBLE_MS.
 let gesture=null,lastClick={id:null,at:0,busy:0},still={id:null,timer:0},busy=0;
 // A node clicked holds still until a second click could come, so a double-click lands on a moving graph too.
 const holdStill=id=>{
  clearTimeout(still.timer);letGo();
  const point=layout.point(id);if(!point||point.fixed)return;
  point.fixed=true;still.id=id;still.timer=setTimeout(letGo,DOUBLE_MS+40);
 };
 function letGo(){const point=still.id&&layout.point(still.id);if(point&&!model.pinned.has(still.id))point.fixed=false;still.id=null;}

 function measure(){
  const width=Number(frameBox.clientWidth)||0,height=Number(frameBox.clientHeight)||0;
  if(width>0&&height>0&&(width!==view.width||height!==view.height)){view.width=width;view.height=height;applyView();return true;}
  return false;
 }
 function applyView(){
  const w=view.width/view.scale,h=view.height/view.scale;
  svg.setAttribute('viewBox',[view.cx-w/2,view.cy-h/2,w,h].map(round).join(' '));
 }
 function toWorld(clientX,clientY,rect){return {x:view.cx+(clientX-rect.left-rect.width/2)/view.scale,y:view.cy+(clientY-rect.top-rect.height/2)/view.scale};}
 /** Fit the shown nodes (or `ids`) into the window. */
 function fit(ids){
  measure();
  const box=layout.bounds(ids&&ids.length?ids:null);if(!box)return;
  const pad=40,scale=Math.min((view.width-pad*2)/Math.max(box.width,1),(view.height-pad*2)/Math.max(box.height,1));
  view.scale=Math.max(0.05,Math.min(2.5,scale));view.cx=box.x+box.width/2;view.cy=box.y+box.height/2;applyView();
 }
 function zoom(factor,at){
  const before=view.scale;view.scale=Math.max(0.05,Math.min(6,view.scale*factor));
  if(at){const k=1-before/view.scale;view.cx+=(at.x-view.cx)*k;view.cy+=(at.y-view.cy)*k;}
  touched=true;applyView();draw();
 }
 function center(id){const point=layout.point(id);if(!point)return;measure();view.cx=point.x;view.cy=point.y;applyView();draw();}
 /** Bring a node into view only when it is outside it, as a choice made elsewhere (a table beside the canvas) needs. */
 function reveal(id){
  const point=layout.point(id);if(!point)return;measure();
  const halfWidth=view.width/view.scale/2,halfHeight=view.height/view.scale/2,margin=(point.r||20)+20/view.scale;
  if(Math.abs(point.x-view.cx)>halfWidth-margin||Math.abs(point.y-view.cy)>halfHeight-margin)center(id);else draw();
 }

 /** The model's shown nodes and relationships changed: lay them out again, keeping what was placed. */
 function sync({fitAfter=false}={}){
  shown=[...model.shown].map(id=>model.nodes.get(id)).filter(Boolean);
  relationships=model.shownRelationships();
  layout.set(shown.map(node=>({id:node.id,r:model.radius(node),at:node.at})),relationships.map(r=>({source:r.source,target:r.target})));
  for(const id of model.pinned)layout.pin(id);
  measure();
  const began=Date.now();
  if(fitAfter||!fitted){layout.settle(Math.min(600,80+shown.length));fit();fitted=true;touched=false;}
  busy+=Date.now()-began;
  draw();start();
 }
 function start(){if(!timer&&!disposed)timer=setTimeout(frame,FRAME_MS);}
 function frame(){
  timer=null;if(disposed)return;
  const began=Date.now();let ticks=0;
  while(layout.running&&ticks<4&&Date.now()-began<14){layout.tick();ticks+=1;}
  busy+=Date.now()-began;
  if(!layout.running&&!touched&&!gesture){fit();touched=true;}
  draw();
  if(layout.running||gesture)timer=setTimeout(frame,FRAME_MS);
 }

 // ---- drawing --------------------------------------------------------------------------------------------------------
 function draw(){const began=Date.now();try{paint();}finally{busy+=Date.now()-began;}}
 function paint(){
  if(disposed)return;
  const matches=model.matches,selected=model.selected;
  // Node captions come first, as in the Neo4j Browser; relationship captions take what the budget leaves.
  const textsAllowed=view.scale>=0.45,relBudget=MAX_TEXTS-Math.min(shown.length,MAX_TEXTS);let texts=0,relTexts=0;
  // Relationships between the same two nodes curve apart.
  const groups=new Map();
  for(const r of relationships){const key=r.source<r.target?r.source+'\u0000'+r.target:r.target+'\u0000'+r.source;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(r);}
  const rels=[];
  for(const list of groups.values())list.forEach((r,index)=>{
   const a=layout.point(r.source),b=layout.point(r.target);if(!a||!b)return;
   const style=model.typeStyle(r.type),width=({S:1,M:2,L:3.5})[style.width]||2;
   const geometry=r.source===r.target?loop(a,width,index):arrow(a,b,width,list.length>1?(index-(list.length-1)/2)*22*(r.source<r.target?1:-1):0,model.directed);
   const chosen=selected?.kind==='relationship'&&selected.id===r.id;
   const state=matches?(matches.relationships.has(r.id)?' gv-hit':' gv-dim'):'';
   const colour=style.color==null?'':' gv-c'+style.color;
   let text='',whole='';
   if(textsAllowed&&relTexts<relBudget){
    const caption=model.relationshipCaption(r);
    if(caption){relTexts+=1;const shortText=caption.length>24?caption.slice(0,23)+'…':caption;
     // A caption cut short is read whole by pointing at the relationship (the browser's tooltip).
     if(shortText!==caption)whole=`<title>${escape(caption)}</title>`;
     text=`<text class="gv-rel-text" transform="translate(${round(geometry.mx)} ${round(geometry.my)}) rotate(${round(geometry.angle)})" dy="-3">${escape(shortText)}</text>`;}
   }
   rels.push(`<g class="gv-rel${colour}${chosen?' gv-sel':''}${state}" data-r="${escape(r.id)}">${whole}<path class="gv-hit-area" d="${geometry.line}"/><path class="gv-line" d="${geometry.line}" style="stroke-width:${width}"/>${geometry.head?`<path class="gv-head" d="${geometry.head}"/>`:''}${text}</g>`);
  });
  const nodes=[];
  for(const node of shown){
   const point=layout.point(node.id);if(!point)continue;
   const style=model.labelStyle(model.labelOf(node)),r=model.radius(node);
   const chosen=selected?.kind==='node'&&selected.id===node.id;
   const state=matches?(matches.nodes.has(node.id)?' gv-hit':' gv-dim'):'';
   let caption='',whole='';
   const full=model.caption(node);
   if(textsAllowed&&texts<MAX_TEXTS){
    // A caption that doesn't fit takes a smaller font first, then is cut with an ellipsis.
    const wide=/[\u2e80-\uffef]/.test(full)?1:0.56;
    let size=NODE_FONT[style.size]||9.5,room=Math.max(2,Math.floor(r*2*0.88/(size*wide)));
    if(full.length>room){size=Math.max(7,size*0.82);room=Math.max(2,Math.floor(r*2*0.88/(size*wide)));}
    const textValue=full.length>room?full.slice(0,Math.max(1,room-1))+'…':full;
    texts+=1;caption=`<text class="gv-node-text" dy="0.35em" style="font-size:${size}px">${escape(textValue)}</text>`;
    if(textValue!==full)whole=`<title>${escape(full)}</title>`;
   }else if(full)whole=`<title>${escape(full)}</title>`;
   // A caption cut short, or not drawn at this zoom, is read whole by pointing at the node (the browser's tooltip).
   const ring=chosen?`<circle class="gv-ring" r="${r+5}"/>`:'';
   nodes.push(`<g class="gv-node gv-c${style.color}${chosen?' gv-sel':''}${model.pinned.has(node.id)?' gv-pin':''}${state}" data-n="${escape(node.id)}" transform="translate(${round(point.x)} ${round(point.y)})">${whole}${ring}<circle class="gv-dot" r="${r}"/>${caption}</g>`);
  }
  relsNode.innerHTML=chunked(rels);
  nodesNode.innerHTML=chunked(nodes);
 }
 // One markup write is bounded (300,000 characters); past that the rest is dropped rather than refused whole.
 function chunked(parts){let size=0,out=[];for(const part of parts){size+=part.length;if(size>280000)break;out.push(part);}return out.join('');}

 // ---- gestures -------------------------------------------------------------------------------------------------------
 const hit=target=>{
  if(!target)return null;
  const node=target.closest('[data-n]');if(node)return {kind:'node',id:node.getAttribute('data-n')};
  const rel=target.closest('[data-r]');if(rel)return {kind:'relationship',id:rel.getAttribute('data-r')};
  return null;
 };
 svg.addEventListener('pointerdown',event=>{
  if(event.button)return;
  const rect=svg.getBoundingClientRect(),item=hit(event.target),world=toWorld(event.clientX,event.clientY,rect);
  gesture={rect,item,startX:event.clientX,startY:event.clientY,cx:view.cx,cy:view.cy,world,dragging:false};
  if(item?.kind==='node')holdStill(item.id);
  moved=false;
 });
 svg.addEventListener('pointermove',event=>{
  if(!gesture)return;
  const dx=event.clientX-gesture.startX,dy=event.clientY-gesture.startY;
  if(!gesture.dragging&&dx*dx+dy*dy<16)return;
  gesture.dragging=true;moved=true;
  if(gesture.item?.kind==='node'){
   const world=toWorld(event.clientX,event.clientY,gesture.rect);
   layout.pin(gesture.item.id,world.x,world.y);model.pinned.add(gesture.item.id);layout.hold(true);start();
  }else{touched=true;view.cx=gesture.cx-dx/view.scale;view.cy=gesture.cy-dy/view.scale;applyView();}
 });
 const end=event=>{
  if(!gesture)return;
  const done=gesture;gesture=null;layout.hold(false);
  if(done.dragging){if(done.item?.kind==='node'){touched=true;draw();if(o.onChange)o.onChange({pinned:done.item.id});}start();return;}
  if(event.type!=='pointerup')return;
  const item=done.item,now=Date.now();
  if(item?.kind==='node'&&lastClick.id===item.id&&now-lastClick.at-(busy-lastClick.busy)<DOUBLE_MS){
   lastClick={id:null,at:0,busy:0};if(o.onToggle)o.onToggle(item.id);return;
  }
  lastClick={id:item?.kind==='node'?item.id:null,at:now,busy};
  model.select(item?.kind||null,item?.id);draw();
  if(o.onSelect)o.onSelect(model.selected);
 };
 svg.addEventListener('pointerup',end);svg.addEventListener('pointerleave',end);svg.addEventListener('pointercancel',end);
 svg.addEventListener('wheel',event=>{
  const rect=svg.getBoundingClientRect(),at=toWorld(event.clientX,event.clientY,rect);
  const delta=event.deltaMode===1?event.deltaY*16:event.deltaY;
  zoom(Math.exp(-delta*(event.ctrlKey?0.01:0.0015)),at);
 });
 svg.addEventListener('keydown',event=>{
  if(event.key==='+'||event.key==='=')zoom(1.25);
  else if(event.key==='-'||event.key==='_')zoom(0.8);
  else if(event.key==='0'){fit();draw();}
  else if(event.key==='Escape'){model.select(null);draw();if(o.onSelect)o.onSelect(null);}
 });
 for(const button of container.querySelectorAll('[data-zoom]')){
  const kind=button.getAttribute('data-zoom');
  button.addEventListener('click',()=>{if(kind==='fit'){fit();touched=true;draw();}else zoom(kind==='in'?1.3:1/1.3);});
 }
 // The canvas has no resize event in the frame: look at its size now and then.
 const watch=()=>{if(disposed)return;if(measure())draw();sizeTimer=setTimeout(watch,900);};
 sizeTimer=setTimeout(watch,900);

 return {
  layout,sync,draw,start,fit(ids){fit(ids);touched=true;draw();},zoom,center,reveal,
  /** How the canvas is looking at the graph now, for the describe action. */
  viewState:()=>({scale:round(view.scale),moved}),
  /** Pin or unpin a node from outside (the inspector). */
  pin(id,on){if(on){layout.pin(id);model.pinned.add(id);}else{layout.unpin(id);model.pinned.delete(id);layout.heat(0.3);start();}draw();},
  dispose(){disposed=true;clearTimeout(timer);clearTimeout(sizeTimer);clearTimeout(still.timer);container.replaceChildren();},
 };
}

/** A straight or curved arrow between two circles, ending at the target's edge. */
export function arrow(a,b,width,offset,directed=true){
 const dx=b.x-a.x,dy=b.y-a.y,length=Math.sqrt(dx*dx+dy*dy)||1,ux=dx/length,uy=dy/length,nx=-uy,ny=ux;
 const headLength=directed?7+width*1.6:0,headWidth=3.5+width;
 if(!offset){
  const sx=a.x+ux*a.r,sy=a.y+uy*a.r,ex=b.x-ux*b.r,ey=b.y-uy*b.r,bx=ex-ux*headLength,by=ey-uy*headLength;
  const angle=Math.atan2(dy,dx)*180/Math.PI;
  return {line:`M${round(sx)} ${round(sy)}L${round(bx)} ${round(by)}`,head:directed?headPath(ex,ey,ux,uy,headLength,headWidth):'',
   mx:(sx+ex)/2,my:(sy+ey)/2,angle:upright(angle)};
 }
 const cx=(a.x+b.x)/2+nx*offset*2,cy=(a.y+b.y)/2+ny*offset*2;
 const toward=(p,qx,qy)=>{const x=qx-p.x,y=qy-p.y,l=Math.sqrt(x*x+y*y)||1;return {x:p.x+x/l*p.r,y:p.y+y/l*p.r};};
 const s=toward(a,cx,cy),e=toward(b,cx,cy);
 const tx=e.x-cx,ty=e.y-cy,tl=Math.sqrt(tx*tx+ty*ty)||1,vx=tx/tl,vy=ty/tl;
 const bx=e.x-vx*headLength,by=e.y-vy*headLength;
 const mx=0.25*s.x+0.5*cx+0.25*bx,my=0.25*s.y+0.5*cy+0.25*by;
 return {line:`M${round(s.x)} ${round(s.y)}Q${round(cx)} ${round(cy)} ${round(bx)} ${round(by)}`,head:directed?headPath(e.x,e.y,vx,vy,headLength,headWidth):'',
  mx,my,angle:upright(Math.atan2(by-s.y,bx-s.x)*180/Math.PI)};
}
/** A relationship from a node to itself: a loop above it. */
export function loop(a,width,index){
 const spread=0.45+index*0.12,lift=a.r*(2.4+index*0.7),up=-Math.PI/2;
 const p1={x:a.x+Math.cos(up-spread)*a.r,y:a.y+Math.sin(up-spread)*a.r},p2={x:a.x+Math.cos(up+spread)*a.r,y:a.y+Math.sin(up+spread)*a.r};
 const c1={x:a.x+Math.cos(up-spread*1.6)*lift,y:a.y+Math.sin(up-spread*1.6)*lift},c2={x:a.x+Math.cos(up+spread*1.6)*lift,y:a.y+Math.sin(up+spread*1.6)*lift};
 const tx=p2.x-c2.x,ty=p2.y-c2.y,tl=Math.sqrt(tx*tx+ty*ty)||1,vx=tx/tl,vy=ty/tl,headLength=7+width*1.6;
 const bx=p2.x-vx*headLength,by=p2.y-vy*headLength;
 return {line:`M${round(p1.x)} ${round(p1.y)}C${round(c1.x)} ${round(c1.y)} ${round(c2.x)} ${round(c2.y)} ${round(bx)} ${round(by)}`,
  head:headPath(p2.x,p2.y,vx,vy,headLength,3.5+width),mx:a.x,my:a.y-lift*0.78,angle:0};
}
function headPath(ex,ey,ux,uy,length,width){
 const bx=ex-ux*length,by=ey-uy*length,nx=-uy*width,ny=ux*width;
 return `M${round(ex)} ${round(ey)}L${round(bx+nx)} ${round(by+ny)}L${round(bx-nx)} ${round(by-ny)}Z`;
}
function upright(angle){return angle>90?angle-180:angle<-90?angle+180:angle;}
