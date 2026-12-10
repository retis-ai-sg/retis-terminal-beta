import capture from './preview-capture-vendor.js';

const svgNamespace='http://www.w3.org/2000/svg';
const paintProperties=['fill','fill-opacity','stroke','stroke-opacity','stroke-width','stroke-linecap','stroke-linejoin','stroke-dasharray','stroke-dashoffset','opacity','color','font-family','font-size','font-weight','text-anchor','dominant-baseline','visibility','display'];

const load=src=>{
 const image=new Image();
 const ready=new Promise((resolve,reject)=>{image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('Preview rasterization failed.'));});
 image.src=src;return ready;
};

/** The DOM capture library copies HTML styles but omits computed SVG styles.
 * `overlays` are pictures agent views drew of their own frames ({image, x, y, width, height} in the node's CSS pixels),
 * drawn over the capture where each frame is. */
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
 for(const overlay of options.overlays||[])context.drawImage(await load(overlay.image),overlay.x*x,overlay.y*y,overlay.width*x,overlay.height*y);
 return canvas;
}
