/** A bounded picture of this frame's own document, for a last-known-good preview.
 *
 * Painted onto a canvas from layout boxes and computed styles. The frame may load
 * no images (img-src 'none'), so nothing is serialized into an <img>, fetched or
 * decoded. A view's own canvases (pictures it drew with drawMesh, raster.mjs) are
 * copied as they show. Owner code never reaches this module; only the trusted
 * frame calls it (frame.mjs), when its container asks (host.mjs AgentView#preview).
 */
export const PREVIEW_LIMITS=Object.freeze({maxWidth:960,maxHeight:600,maxBytes:240000});
const SVG='http://www.w3.org/2000/svg';
const COLOR=/^(?:#[a-f0-9]{3,8}|rgba?\([\d.,\s%/]+\))$/i;
const SKIP=new Set(['script','style','template','head','title','meta','link','noscript','option','optgroup','datalist','dialog']);
const SVG_SKIP=new Set(['defs','marker','title','desc','clipPath','mask','symbol','pattern','linearGradient','radialGradient','style','metadata','foreignObject']);
const SHAPES=new Set(['path','rect','circle','ellipse','line','polyline','polygon']);
// Boxes whose content stays inside them: off-screen ones are skipped whole, so long tables stay cheap.
const CONTAINED=new Set(['table-row','table-row-group','table-header-group','table-footer-group','list-item']);

export function previewLimits(value={}){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['maxWidth','maxHeight','maxBytes','background'].includes(key)))throw Error('Invalid preview request');
 const limits={...PREVIEW_LIMITS,...value};
 for(const key of Object.keys(PREVIEW_LIMITS))if(!Number.isInteger(limits[key])||limits[key]<1||limits[key]>PREVIEW_LIMITS[key])throw Error('Invalid preview request');
 if(limits.background!==undefined&&(typeof limits.background!=='string'||!COLOR.test(limits.background)))throw Error('Invalid preview request');
 return limits;
}

/** A frame's answer must be a bounded JPEG of at most the requested size. */
export function checkedPreview(value,limits){
 if(!value||typeof value!=='object'||Object.keys(value).sort().join()!=='height,image,width')throw Error('Invalid view preview');
 const {image,width,height}=value;
 if(typeof image!=='string'||image.length>limits.maxBytes||!/^data:image\/jpeg;base64,\/9j\/[A-Za-z0-9+/]+={0,2}$/.test(image))throw Error('Invalid view preview');
 if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>limits.maxWidth||height>limits.maxHeight)throw Error('Invalid view preview');
 return {image,width,height};
}

const visible=color=>!!color&&color!=='none'&&color!=='transparent'&&!/^rgba\(.*,\s*0\)$/.test(color);
// Controls left to the platform keep their user-agent outset/inset border; draw the thin native frame instead.
const native=(element,style)=>['button','input','select','textarea'].includes(element.localName)&&style.appearance!=='none'&&['outset','inset'].includes(style.borderTopStyle);
const px=value=>parseFloat(value)||0;
function font(style){
 const caps=style.fontVariantCaps==='small-caps'?'small-caps ':'';
 return `${style.fontStyle} ${caps}${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
}
function transformed(text,style){
 if(style.textTransform==='uppercase')return text.toUpperCase();
 if(style.textTransform==='lowercase')return text.toLowerCase();
 if(style.textTransform==='capitalize')return text.replace(/(^|\s)(\S)/g,(_,space,letter)=>space+letter.toUpperCase());
 return text;
}

class Painter{
 constructor(document,context,scale,{deadline,maxNodes=30000,maxWords=20000}){
  Object.assign(this,{document,context,scale,deadline,maxNodes,maxWords,nodes:0,words:0});
  this.clip={left:0,top:0,right:document.defaultView.innerWidth,bottom:document.defaultView.innerHeight};
  this.styles=new Map();this.metrics=new Map();this.range=document.createRange();
 }
 style(element){let style=this.styles.get(element);if(!style){style=this.document.defaultView.getComputedStyle(element);this.styles.set(element,style);}return style;}
 budget(){if(++this.nodes>this.maxNodes||Date.now()>this.deadline)throw Error('This view is too large to draw a preview.');}
 setFont(style){
  const context=this.context;context.font=font(style);
  if('letterSpacing' in context)context.letterSpacing=style.letterSpacing==='normal'?'0px':style.letterSpacing;
  let metric=this.metrics.get(context.font);
  if(!metric){const m=context.measureText('Hg'),size=px(style.fontSize);
   metric={ascent:m.fontBoundingBoxAscent??size*.8,descent:m.fontBoundingBoxDescent??size*.2};this.metrics.set(context.font,metric);}
  return metric;
 }
 // Text sits where the browser laid it out: one range per word, per character when a word wraps.
 word(node,start,end,style,metric){
  if(++this.words>this.maxWords)throw Error('This view is too large to draw a preview.');
  this.range.setStart(node,start);this.range.setEnd(node,end);
  const rects=this.range.getClientRects();if(!rects.length)return;
  const text=node.data.slice(start,end);
  if(rects.length>1&&end-start>1){
   for(let i=start;i<end;){const step=node.data.codePointAt(i)>0xffff?2:1;this.word(node,i,i+step,style,metric);i+=step;}
   return;
  }
  const r=rects[0];if(!r.width)return;
  const baseline=r.top+(r.height-metric.ascent-metric.descent)/2+metric.ascent;
  this.context.fillText(transformed(text,style),r.left,baseline);
  if(style.textDecorationLine.includes('underline'))this.underline(style,r.left,r.right,baseline+Math.max(1,metric.descent/3));
 }
 underline(style,left,right,y){
  const context=this.context,width=Math.max(1,px(style.fontSize)/14);
  context.save();context.strokeStyle=style.textDecorationColor;context.lineWidth=width;
  context.setLineDash(style.textDecorationStyle==='dotted'?[width,width]:style.textDecorationStyle==='dashed'?[width*3,width*2]:[]);
  context.beginPath();context.moveTo(left,y);context.lineTo(right,y);context.stroke();context.restore();
 }
 // A summary's disclosure triangle is a ::marker, not a text node.
 marker(element,style,r){
  if(style.display!=='list-item'||style.listStyleType==='none')return;
  const metric=this.setFont(style),size=px(style.fontSize)*.32,x=r.left+px(style.borderLeftWidth)+px(style.paddingLeft)+size;
  const y=r.top+px(style.borderTopWidth)+px(style.paddingTop)+(metric.ascent+metric.descent)/2+.5,context=this.context;
  context.fillStyle=style.color;context.beginPath();
  if(element.parentElement?.open){context.moveTo(x-size,y-size*.6);context.lineTo(x+size,y-size*.6);context.lineTo(x,y+size*.8);}
  else{context.moveTo(x-size*.6,y-size);context.lineTo(x+size*.8,y);context.lineTo(x-size*.6,y+size);}
  context.closePath();context.fill();
 }
 text(node){
  const parent=node.parentElement;if(!parent||!/\S/.test(node.data))return;
  const style=this.style(parent);if(style.visibility!=='visible')return;
  const metric=this.setFont(style);this.context.fillStyle=style.color;
  for(const match of node.data.matchAll(/\S+/g))this.word(node,match.index,match.index+match[0].length,style,metric);
 }
 radii(style,r){
  const corner=value=>{const [x]=value.split(' ');return x.endsWith('%')?px(x)/100*Math.min(r.width,r.height):px(x);};
  const values=[style.borderTopLeftRadius,style.borderTopRightRadius,style.borderBottomRightRadius,style.borderBottomLeftRadius].map(corner);
  return values.some(Boolean)?values.map(v=>Math.min(v,r.width/2,r.height/2)):0;
 }
 box(style,r,element){
  const context=this.context;
  if(element&&native(element,style)){
   context.beginPath();context.roundRect(r.left+.5,r.top+.5,r.width-1,r.height-1,element.localName==='button'||['button','submit','reset'].includes(element.type)?3:2);
   context.fillStyle=visible(style.backgroundColor)?style.backgroundColor:'#ffffff';context.fill();context.strokeStyle='#767676';context.lineWidth=1;context.stroke();return;
  }
  const radii=this.radii(style,r);
  const shape=()=>{context.beginPath();radii?context.roundRect(r.left,r.top,r.width,r.height,radii):context.rect(r.left,r.top,r.width,r.height);};
  if(visible(style.backgroundColor)){context.fillStyle=style.backgroundColor;shape();context.fill();}
  const sides=['Top','Right','Bottom','Left'].map(side=>({width:px(style['border'+side+'Width']),color:style['border'+side+'Color'],line:style['border'+side+'Style']}))
   .map(side=>({...side,width:['none','hidden'].includes(side.line)||!visible(side.color)?0:side.width}));
  if(!sides.some(side=>side.width))return;
  const [top,right,bottom,left]=sides;
  if(radii&&sides.every(side=>side.width===top.width&&side.color===top.color)){
   context.strokeStyle=top.color;context.lineWidth=top.width;context.setLineDash(this.dash(top));
   const inset=top.width/2;context.beginPath();context.roundRect(r.left+inset,r.top+inset,r.width-top.width,r.height-top.width,radii.map(v=>Math.max(0,v-inset)));context.stroke();
   context.setLineDash([]);return;
  }
  const edges=[[top,r.left,r.top+top.width/2,r.right,r.top+top.width/2],[right,r.right-right.width/2,r.top,r.right-right.width/2,r.bottom],
   [bottom,r.left,r.bottom-bottom.width/2,r.right,r.bottom-bottom.width/2],[left,r.left+left.width/2,r.top,r.left+left.width/2,r.bottom]];
  for(const [side,x1,y1,x2,y2] of edges){
   if(!side.width)continue;
   context.strokeStyle=side.color;context.lineWidth=side.width;context.setLineDash(this.dash(side));
   context.beginPath();context.moveTo(x1,y1);context.lineTo(x2,y2);context.stroke();
  }
  context.setLineDash([]);
 }
 dash(side){return side.line==='dashed'?[side.width*3,side.width*2]:side.line==='dotted'?[side.width,side.width]:[];}
 // Form values are not text nodes; draw what the control shows.
 control(element,style,r){
  const tag=element.localName,context=this.context;
  const inner={left:r.left+px(style.borderLeftWidth)+px(style.paddingLeft),right:r.right-px(style.borderRightWidth)-px(style.paddingRight),
   top:r.top+px(style.borderTopWidth)+px(style.paddingTop),bottom:r.bottom-px(style.borderBottomWidth)-px(style.paddingBottom)};
  const line=(text,y,color=style.color)=>{const metric=this.setFont(style);context.fillStyle=color;context.fillText(transformed(text,style),inner.left,y+metric.ascent);return metric;};
  const middle=()=>{const metric=this.setFont(style);return (inner.top+inner.bottom-metric.ascent-metric.descent)/2;};
  context.save();context.beginPath();context.rect(inner.left,inner.top,Math.max(0,inner.right-inner.left),Math.max(0,inner.bottom-inner.top));context.clip();
  if(tag==='input'&&['checkbox','radio'].includes(element.type)){
   context.restore();
   if(style.appearance==='none')return;
   const size=Math.min(r.width,r.height)-2,x=r.left+r.width/2,y=r.top+r.height/2,accent=visible(style.accentColor)&&style.accentColor!=='auto'?style.accentColor:'#0b6bcb';
   context.beginPath();element.type==='radio'?context.arc(x,y,size/2,0,Math.PI*2):context.roundRect(x-size/2,y-size/2,size,size,2);
   context.fillStyle=element.checked?accent:'#ffffff';context.fill();context.strokeStyle=element.checked?accent:'#767676';context.lineWidth=1;context.stroke();
   if(element.checked){context.fillStyle='#ffffff';context.beginPath();element.type==='radio'?context.arc(x,y,size/5,0,Math.PI*2):context.rect(x-size/4,y-size/4,size/2,size/2);context.fill();}
   return;
  }
  if(tag==='input'&&!['hidden','range','color','file','image'].includes(element.type)){
   const value=element.type==='password'?'•'.repeat(element.value.length):element.value;
   const text=value||element.placeholder||'';
   if(text){const y=middle(),metric=this.setFont(style),width=context.measureText(text).width;
    const left=['button','submit','reset'].includes(element.type)?(inner.left+inner.right-width)/2:inner.left;
    context.fillStyle=style.color;if(!value)context.globalAlpha*=.55;context.fillText(text,left,y+metric.ascent);}
  }else if(tag==='select'){
   const options=[...element.options];
   if(element.multiple||element.size>1){
    let y=inner.top;const metric=this.setFont(style),height=(metric.ascent+metric.descent)*1.2;
    for(const option of options.slice(element.scrollTop/height|0)){if(y>inner.bottom)break;if(option.selected){context.fillStyle='rgba(11,107,203,.25)';context.fillRect(inner.left,y,inner.right-inner.left,height);}line(option.label||option.text,y+height*.1);y+=height;}
   }else{
    const option=element.selectedOptions?.[0];if(option)line(option.label||option.text,middle());
    if(style.appearance!=='none'){const x=r.right-px(style.borderRightWidth)-9,y=(r.top+r.bottom)/2;context.restore();context.save();
     context.strokeStyle=style.color;context.lineWidth=1.5;context.beginPath();context.moveTo(x-4,y-2);context.lineTo(x,y+2);context.lineTo(x+4,y-2);context.stroke();}
   }
  }else if(tag==='textarea'){
   const metric=this.setFont(style),height=px(style.lineHeight)||(metric.ascent+metric.descent)*1.2,width=inner.right-inner.left;
   let y=inner.top-element.scrollTop;context.fillStyle=style.color;
   for(const paragraph of element.value.split('\n')){
    let row='';
    for(const word of paragraph.split(/(\s+)/)){if(row&&context.measureText(row+word).width>width){context.fillText(row,inner.left,y+metric.ascent);y+=height;row=word.trimStart();}else row+=word;}
    context.fillText(row,inner.left,y+metric.ascent);y+=height;if(y>inner.bottom)break;
   }
  }
  context.restore();
 }
 // A canvas the view drew on shows its pixels stretched over its content box. Its pictures were decoded from bytes
 // in this frame (raster.mjs), so the canvas stays readable; a canvas that is not is left as its box.
 canvas(element,style,r){
  if(!element.width||!element.height)return;
  const left=r.left+px(style.borderLeftWidth)+px(style.paddingLeft),top=r.top+px(style.borderTopWidth)+px(style.paddingTop);
  const width=r.right-px(style.borderRightWidth)-px(style.paddingRight)-left,height=r.bottom-px(style.borderBottomWidth)-px(style.paddingBottom)-top;
  if(width>0&&height>0)try{this.context.drawImage(element,left,top,width,height);}catch{}
 }
 element(element,opacity){
  this.budget();
  if(SKIP.has(element.localName))return;
  const style=this.style(element);if(style.display==='none')return;
  opacity*=Number(style.opacity);if(!(opacity>.01))return;
  if(element.namespaceURI===SVG&&element.localName!=='svg')return this.svg(element,style,opacity);
  const context=this.context,root=element===this.document.documentElement,clips=style.overflowX!=='visible'&&style.overflowY!=='visible';
  if(!root&&(clips||CONTAINED.has(style.display))&&style.position!=='fixed'){
   const r=element.getBoundingClientRect(),c=this.clip;
   if(r.bottom<c.top||r.top>c.bottom||r.right<c.left||r.left>c.right)return;
  }
  context.save();context.globalAlpha=opacity;
  if(style.visibility==='visible'){
   if(root){
    const body=this.document.body,background=visible(style.backgroundColor)?style.backgroundColor:body?this.style(body).backgroundColor:'';
    if(visible(background)){context.fillStyle=background;context.fillRect(0,0,this.document.defaultView.innerWidth,this.document.defaultView.innerHeight);}
   }else for(const r of style.display==='inline'?element.getClientRects():[element.getBoundingClientRect()])if(r.width&&r.height)this.box(style,r,element);
   if(['input','select','textarea'].includes(element.localName))this.control(element,style,element.getBoundingClientRect());
   if(element.localName==='canvas')this.canvas(element,style,element.getBoundingClientRect());
   if(element.localName==='summary'&&element.parentElement?.localName==='details')this.marker(element,style,element.getBoundingClientRect());
  }
  if(['input','select','textarea'].includes(element.localName)){context.restore();return;}
  const outer=this.clip;
  if(!root&&element!==this.document.body&&(style.overflowX!=='visible'||style.overflowY!=='visible')){
   const r=element.getBoundingClientRect(),left=r.left+px(style.borderLeftWidth),top=r.top+px(style.borderTopWidth);
   const width=Math.max(0,r.width-px(style.borderLeftWidth)-px(style.borderRightWidth)),height=Math.max(0,r.height-px(style.borderTopWidth)-px(style.borderBottomWidth));
   context.beginPath();context.rect(left,top,width,height);context.clip();
   this.clip={left:Math.max(outer.left,left),top:Math.max(outer.top,top),right:Math.min(outer.right,left+width),bottom:Math.min(outer.bottom,top+height)};
  }
  try{this.pseudo(element,style,opacity,true);this.children(element,opacity);this.pseudo(element,style,opacity,false);}finally{this.clip=outer;}
  context.restore();
 }
 // Boxes a stylesheet adds: a ::before or ::after placed absolutely in its positioned element, such as a list's
 // splitter line (kit/list-detail.css). Their background and border are drawn, not their text; one with a negative
 // z-index goes under the element's content (below), any other over it.
 pseudo(element,style,opacity,below){
  if(style.position==='static')return;
  for(const which of ['::before','::after']){
   const p=this.document.defaultView.getComputedStyle(element,which);
   if(['none','normal'].includes(p.content)||p.display==='none'||p.position!=='absolute'||p.visibility!=='visible'||((parseInt(p.zIndex,10)||0)<0)!==below)continue;
   const [left,top,width,height]=[p.left,p.top,p.width,p.height].map(value=>/^-?[\d.]+px$/.test(value)?parseFloat(value):NaN);
   const alpha=opacity*Number(p.opacity);
   if(![left,top,width,height].every(Number.isFinite)||width<=0||height<=0||!(alpha>.01))continue;
   const r=element.getBoundingClientRect(),x=r.left+px(style.borderLeftWidth)+left+px(p.marginLeft),y=r.top+px(style.borderTopWidth)+top+px(p.marginTop);
   this.context.save();this.context.globalAlpha=alpha;this.box(p,{left:x,top:y,width,height,right:x+width,bottom:y+height},null);this.context.restore();
  }
 }
 // Approximate stacking: negative z-index, normal flow, positioned, then positive z-index.
 children(element,opacity){
  const nodes=element.localName==='details'&&!element.open?[...element.children].filter(child=>child.localName==='summary'):[...element.childNodes];
  const layers=[[],[],[],[]];
  nodes.forEach((node,order)=>{
   if(node.nodeType!==1){if(node.nodeType===3)layers[1].push({node,order,z:0});return;}
   const style=this.style(node),positioned=style.position!=='static',z=parseInt(style.zIndex,10)||0;
   layers[!positioned?1:z<0?0:z>0?3:2].push({node,order,z});
  });
  for(const layer of layers){
   layer.sort((a,b)=>a.z-b.z||a.order-b.order);
   for(const {node} of layer){if(node.nodeType===3){this.budget();this.text(node);}else this.element(node,opacity);}
  }
 }
 svg(element,style,opacity){
  const tag=element.localName;
  if(SVG_SKIP.has(tag))return;
  if(tag==='text')return this.svgText(element,opacity);
  if(!SHAPES.has(tag)){for(const child of element.children)this.element(child,opacity);return;}
  if(style.visibility!=='visible')return;
  const m=element.getScreenCTM?.();if(!m)return;
  const path=this.shape(element);if(!path)return;
  const context=this.context,s=this.scale;
  context.save();context.globalAlpha=opacity;context.setTransform(s*m.a,s*m.b,s*m.c,s*m.d,s*m.e,s*m.f);
  if(tag!=='line'&&visible(style.fill)&&!style.fill.startsWith('url')){
   context.globalAlpha=opacity*Number(style.fillOpacity);context.fillStyle=style.fill;context.fill(path,style.fillRule==='evenodd'?'evenodd':'nonzero');
  }
  if(visible(style.stroke)&&!style.stroke.startsWith('url')&&px(style.strokeWidth)>0){
   context.globalAlpha=opacity*Number(style.strokeOpacity);context.strokeStyle=style.stroke;
   context.lineCap=style.strokeLinecap;context.lineJoin=style.strokeLinejoin;context.miterLimit=Number(style.strokeMiterlimit)||4;
   context.setLineDash(style.strokeDasharray==='none'?[]:style.strokeDasharray.split(/[\s,]+/).map(px));context.lineDashOffset=px(style.strokeDashoffset);
   let stroke=path;context.lineWidth=px(style.strokeWidth);
   if(style.vectorEffect==='non-scaling-stroke'){stroke=new Path2D();stroke.addPath(path,new DOMMatrix([m.a,m.b,m.c,m.d,m.e,m.f]));context.setTransform(s,0,0,s,0,0);}
   context.stroke(stroke);
  }
  context.restore();
 }
 shape(element){
  const path=new Path2D(),value=name=>element[name]?.baseVal?.value??px(element.getAttribute(name));
  switch(element.localName){
   case 'path':return new Path2D(element.getAttribute('d')||'');
   case 'rect':{const width=value('width'),height=value('height');if(!(width>0&&height>0))return null;
    const rx=element.hasAttribute('rx')?value('rx'):element.hasAttribute('ry')?value('ry'):0,ry=element.hasAttribute('ry')?value('ry'):rx;
    rx||ry?path.roundRect(value('x'),value('y'),width,height,[{x:Math.min(rx,width/2),y:Math.min(ry,height/2)}]):path.rect(value('x'),value('y'),width,height);return path;}
   case 'circle':path.arc(value('cx'),value('cy'),value('r'),0,Math.PI*2);return path;
   case 'ellipse':path.ellipse(value('cx'),value('cy'),value('rx'),value('ry'),0,0,Math.PI*2);return path;
   case 'line':path.moveTo(value('x1'),value('y1'));path.lineTo(value('x2'),value('y2'));return path;
   default:{const points=[...(element.points||[])];if(points.length<2)return null;
    path.moveTo(points[0].x,points[0].y);for(const point of points.slice(1))path.lineTo(point.x,point.y);
    if(element.localName==='polygon')path.closePath();return path;}
  }
 }
 // Each text or tspan run is drawn from where the browser placed its first character.
 svgText(text,opacity){
  const m=text.getScreenCTM?.();if(!m)return;
  const runs=[];let index=0,space=true;
  const walk=element=>{for(const node of element.childNodes){
   this.budget();
   if(node.nodeType===1){if(node.localName==='tspan'&&this.style(node).display!=='none')walk(node);continue;}
   if(node.nodeType!==3)continue;
   let start=null,content='';
   for(const character of node.data){
    if(/\s/.test(character)){if(!space){index++;content+=' ';space=true;}}
    else{if(start===null)start=index;index++;content+=character;space=false;}
   }
   if(start!==null)runs.push({element,start,content:content.trim()});
  }};
  walk(text);
  const context=this.context,s=this.scale;
  for(const run of runs){
   if(++this.words>this.maxWords)throw Error('This view is too large to draw a preview.');
   const style=this.style(run.element);if(style.visibility!=='visible')continue;
   let point;try{point=text.getStartPositionOfChar(run.start);}catch{continue;}
   context.save();context.globalAlpha=opacity;context.setTransform(s*m.a,s*m.b,s*m.c,s*m.d,s*m.e,s*m.f);this.setFont(style);
   context.textAlign='left';context.textBaseline='alphabetic';
   const label=transformed(run.content,style);
   if(visible(style.fill)&&!style.fill.startsWith('url')){context.globalAlpha=opacity*Number(style.fillOpacity);context.fillStyle=style.fill;context.fillText(label,point.x,point.y);}
   if(visible(style.stroke)&&!style.stroke.startsWith('url')&&px(style.strokeWidth)>0){context.globalAlpha=opacity*Number(style.strokeOpacity);context.strokeStyle=style.stroke;context.lineWidth=px(style.strokeWidth);context.strokeText(label,point.x,point.y);}
   context.restore();
  }
 }
}

/** Only a started, idle view that shows no error answers, so a busy or failed instance is never kept. */
export function previewState(main,{started,failed,pending}){
 if(!started||failed)return 'This view is not ready.';
 if(pending||main.querySelector('[aria-busy="true"]'))return 'This view is busy.';
 if([...main.querySelectorAll('[role=alert]')].some(node=>node.textContent.trim()&&node.getClientRects().length))return 'This view shows an error.';
 if(!main.textContent.trim()&&!main.querySelector('svg,canvas'))return 'This view has nothing to show.';
 return null;
}

/** Paint the frame's viewport into a bounded JPEG data URL, or throw. */
export function paintPreview(document,value={},{timeoutMs=2000,maxNodes,maxWords}={}){
 const limits=previewLimits(value),view=document.defaultView,width=view.innerWidth,height=view.innerHeight;
 if(!width||!height)throw Error('This view has no size to draw.');
 const scale=Math.min(1,limits.maxWidth/width,limits.maxHeight/height);
 const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(width*scale));canvas.height=Math.max(1,Math.round(height*scale));
 const context=canvas.getContext('2d');
 context.fillStyle=limits.background||'#ffffff';context.fillRect(0,0,canvas.width,canvas.height);
 context.setTransform(scale,0,0,scale,0,0);
 new Painter(document,context,scale,{deadline:Date.now()+timeoutMs,maxNodes,maxWords}).element(document.documentElement,1);
 for(const quality of [.82,.6,.45]){
  const image=canvas.toDataURL('image/jpeg',quality);
  if(image.length<=limits.maxBytes)return checkedPreview({image,width:canvas.width,height:canvas.height},limits);
 }
 throw Error('This view preview exceeds its size limit.');
}
