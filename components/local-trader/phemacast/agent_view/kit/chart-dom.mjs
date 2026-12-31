/**
 * The few DOM calls the chart kit makes, all of which the confined view runtime provides (createElement(NS),
 * setAttribute, append, remove, textContent). A redraw sets only the attributes that changed: in a confined view each
 * call crosses into the page, so a pan or zoom stays cheap.
 */
const finite=Number.isFinite;
const SVG_NS='http://www.w3.org/2000/svg';
const seen=new WeakMap();

export function html(tag,cls,parent,text){
  const element=document.createElement(tag);
  if(cls)element.setAttribute('class',cls);
  if(text!=null)element.textContent=String(text);
  parent?.append(element);return element;
}
export function svg(tag,attrs,parent,text){
  const element=document.createElementNS(SVG_NS,tag);
  for(const name in attrs)if(attrs[name]!=null)set(element,name,attrs[name]);
  if(text!=null)say(element,text);
  parent?.append(element);return element;
}
/** Sets an attribute unless it already has that value. */
export function set(element,name,value){
  const text=String(value);let known=seen.get(element);
  if(!known)seen.set(element,known=new Map());
  if(known.get(name)===text)return;
  known.set(name,text);element.setAttribute(name,text);
}
/** Sets an element's text unless it already says that. */
export function say(element,value){
  const text=String(value);let known=seen.get(element);
  if(!known)seen.set(element,known=new Map());
  if(known.get('#text')===text)return;
  known.set('#text',text);element.textContent=text;
}
/** A reusable list of elements under `parent`: fill(list) makes or reuses one per item (make(parent) builds one, an
 * element or {g, ...} for a group of them; draw(made, item) updates it) and removes the rest. */
export function pool(parent,make,draw){
  const items=[];
  return list=>{
    list.forEach((item,i)=>{if(!items[i])items[i]=make(parent);draw(items[i],item);});
    for(const extra of items.splice(list.length))(extra.g||extra).remove?.();
  };
}

/** Where a pointer event falls in an svg's own units. */
export function pointerAt(svg,event,width){
  try{
    const m=svg.getScreenCTM?.(),k=m?m.a*m.d-m.b*m.c:0,cx=event.clientX,cy=event.clientY;
    if(k&&finite(k))return {x:(m.d*(cx-m.e)-m.c*(cy-m.f))/k,y:(m.a*(cy-m.f)-m.b*(cx-m.e))/k};
    const box=svg.getBoundingClientRect?.();
    return box&&box.width?{x:(cx-box.left)*width/box.width,y:(cy-box.top)*width/box.width}:{x:NaN,y:NaN};
  }catch{return {x:NaN,y:NaN};}
}

/**
 * Calls onChange({width, height}) when `element` changes size by `least` pixels or more, looking every `every` ms. The
 * confined view runtime has no size observer or resize event, and a chart is drawn at a fixed size, so a container
 * redraws it when its panel is resized or maximized. An element without a width (hidden) is left alone. Returns stop().
 */
export function watchSize(element,onChange,{every=1000,least=4}={}){
  const size=()=>[Math.round(Number(element?.clientWidth)||0),Math.round(Number(element?.clientHeight)||0)];
  let stopped=typeof setTimeout!=='function',last=size();
  const look=()=>{
    if(stopped)return;
    const now=size();
    if(now[0]>0&&(Math.abs(now[0]-last[0])>=least||Math.abs(now[1]-last[1])>=least)){last=now;try{onChange({width:now[0],height:now[1]});}catch{}}
    if(!stopped)setTimeout(look,every);
  };
  if(!stopped)setTimeout(look,every);
  return ()=>{stopped=true;};
}
