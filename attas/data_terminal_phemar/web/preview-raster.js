import capture from './preview-capture-vendor.js';

const svgNamespace='http://www.w3.org/2000/svg';
const paintProperties=['fill','fill-opacity','stroke','stroke-opacity','stroke-width','stroke-linecap','stroke-linejoin','stroke-dasharray','stroke-dashoffset','opacity','color','font-family','font-size','font-weight','text-anchor','dominant-baseline','visibility','display'];

// A box in place of a picture: filled, outlined, and its label centred on as many lines as its width needs.
function box(context,overlay,x,y){
 const left=overlay.x*x,top=overlay.y*y,width=overlay.width*x,height=overlay.height*y;
 if(width<2||height<2)return;
 context.save();
 context.fillStyle=overlay.fill||'#171e28';context.fillRect(left,top,width,height);
 context.strokeStyle=overlay.line||'#26303b';context.lineWidth=Math.max(1,x);context.strokeRect(left+.5,top+.5,width-1,height-1);
 const size=Math.max(9,Math.round(12*x)),label=String(overlay.label||'');
 context.font=`${size}px system-ui,sans-serif`;context.fillStyle=overlay.color||'#8a98aa';context.textAlign='center';context.textBaseline='middle';
 const lines=[],room=Math.max(size*4,width-size*2);let line='';
 // Breaks between words, or between characters in a language written without spaces.
 for(const part of label.match(/\S+\s*|\s+/g)||[]){
  for(const piece of context.measureText(part).width>room?[...part]:[part]){
   if(line&&context.measureText(line+piece).width>room){lines.push(line.trim());line='';}
   line+=piece;
  }
 }
 if(line.trim())lines.push(line.trim());
 const shown=lines.slice(0,Math.max(1,Math.floor((height-size)/(size*1.4)))),start=top+height/2-(shown.length-1)*size*.7;
 context.beginPath();context.rect(left,top,width,height);context.clip();
 shown.forEach((text,i)=>context.fillText(text,left+width/2,start+i*size*1.4));
 context.restore();
}

const load=src=>{
 const image=new Image();
 const ready=new Promise((resolve,reject)=>{image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('Preview rasterization failed.'));});
 image.src=src;return ready;
};

/** The DOM capture library copies HTML styles but omits computed SVG styles.
 * `overlays` are pictures agent views drew of their own frames ({image, x, y, width, height} in the node's CSS pixels),
 * drawn over the capture where each frame is. One without an image ({image: null, label, fill, line, color}) is drawn
 * as a box with its label in the middle. `clip`, when given, is the list of rectangles (the same pixels) an overlay may
 * paint, such as the part of a frame no window in front covers. */
export async function toJpeg(node,options){
 return (await toCanvas(node,options)).toDataURL('image/jpeg',options.quality??.82);
}

/** The same picture as a PNG file, for the clipboard (a window's Save and copy picture, window-save.js). */
export async function toPngBlob(node,options){
 const canvas=await toCanvas(node,options);
 return new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(new Error('The picture could not be made.')),'image/png'));
}

async function toCanvas(node,options){
 const url=await capture.toSvg(node,options);
 const documentCopy=new DOMParser().parseFromString(decodeURIComponent(url.slice(url.indexOf(',')+1)),'image/svg+xml');
 const foreign=documentCopy.documentElement.querySelector('foreignObject');
 const included=n=>{
  for(let p=n;p&&p!==node;p=p.parentElement)if(options.filter&&!options.filter(p))return false;
  return true;
 };
 const originals=[...node.querySelectorAll('*')].filter(n=>n.namespaceURI===svgNamespace&&included(n));
 const clones=[...foreign.querySelectorAll('*')].filter(n=>n.namespaceURI===svgNamespace);
 // Avoid associating styles with unrelated nodes if a custom SVG adds symbols.
 if(originals.length===clones.length)originals.forEach((original,i)=>{
  const computed=getComputedStyle(original);
  for(const property of paintProperties)clones[i].style.setProperty(property,computed.getPropertyValue(property));
 });
 const image=await load('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(documentCopy)));
 const canvas=document.createElement('canvas'),context=canvas.getContext('2d');
 canvas.width=options.canvasWidth||options.width;canvas.height=options.canvasHeight||options.height;
 context.drawImage(image,0,0,canvas.width,canvas.height);
 const x=canvas.width/options.width,y=canvas.height/options.height;
 for(const overlay of options.overlays||[]){
  const picture=overlay.image?await load(overlay.image):null;
  context.save();
  if(Array.isArray(overlay.clip)){context.beginPath();for(const r of overlay.clip)context.rect(r.x*x,r.y*y,r.width*x,r.height*y);context.clip();}
  if(picture)context.drawImage(picture,overlay.x*x,overlay.y*y,overlay.width*x,overlay.height*y);
  else box(context,overlay,x,y);
  context.restore();
 }
 return canvas;
}
