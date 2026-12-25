/** Explicit, bounded local text selection. No file paths or browser handles cross. */
export async function readTextFile(file){
 if(!file)return null;
 if(file.size>100000)throw Error('Choose a text file up to 100 KB.');
 const text=await file.text();
 if(text.includes('\0')||new TextEncoder().encode(text).length>100000)throw Error('Choose a UTF-8 text file up to 100 KB.');
 return {name:String(file.name).replace(/[\u0000-\u001f]/g,'').slice(0,160),text};
}
export function pickTextFile(root){
 if(!navigator.userActivation?.isActive)throw Error('Select a file from an explicit user action.');
 return new Promise((resolve,reject)=>{
  const input=document.createElement('input');input.type='file';input.accept='text/*,application/json,.csv,.geojson';input.hidden=true;root.append(input);
  const finish=(value,error)=>{input.remove();error?reject(error):resolve(value);};
  input.addEventListener('cancel',()=>finish(null),{once:true});
  input.onchange=()=>readTextFile(input.files?.[0]).then(value=>finish(value),error=>finish(null,error));
  input.click();
 });
}

/** Explicit, bounded document selection (Alvin, 2026-12-09, approved for Local Chat's documents): one PDF, Word
 * (.docx), text, Markdown or CSV file of up to 10 MB, chosen from the person's own click. The file stays here in the
 * frame; the view gets a handle with its name and size, and reads it in parts of DOCUMENT_PART bytes (base64, so each
 * fits a view value and a view request). No path or browser handle crosses, and at most DOCUMENT_HELD files are held. */
export const DOCUMENT_BYTES=10*1024*1024,DOCUMENT_PART=180000,DOCUMENT_HELD=4;
const DOCUMENT_TYPES=['.pdf','.docx','.txt','.md','.markdown','.csv'];
// A graph file (Alvin, 2026-12-11, TC1 for Graph View): the same limits, rules and parts, for the graph formats a view
// reads itself (phemacast/agent_view/kit/graph-formats.mjs). Only the type list differs.
const GRAPH_TYPES=['.graphml','.gexf','.gml','.dot','.gv','.json','.csv','.tsv','.txt','.xml'];
const KINDS={
 document:{types:DOCUMENT_TYPES,refusal:'Choose a PDF, Word (.docx), text, Markdown or CSV file.',
  accept:',application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown,text/csv'},
 graph:{types:GRAPH_TYPES,refusal:'Choose a graph file: GraphML, GEXF, GML, DOT, JSON, CSV, TSV, text or XML.',
  accept:',application/json,text/csv,text/tab-separated-values,text/plain,application/xml,text/xml,text/vnd.graphviz'}};
const kindOf=value=>value==='graph'?KINDS.graph:KINDS.document;
const held=new Map();
export function documentFile(file,kind='document'){
 if(!file)return null;
 const name=String(file.name).replace(/[\u0000-\u001f]/g,'').slice(0,160),allowed=kindOf(kind);
 if(!allowed.types.some(type=>name.toLowerCase().endsWith(type)))throw Error(allowed.refusal);
 if(!(file.size>0)||file.size>DOCUMENT_BYTES)throw Error('Choose a file up to 10 MB.');
 if(held.size>=DOCUMENT_HELD)held.delete(held.keys().next().value);
 // crypto.randomUUID exists only in secure pages; random bytes work in every page the frame runs in.
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');held.set(id,file);
 return {file:id,name,size:file.size,parts:Math.ceil(file.size/DOCUMENT_PART)};
}
/** `options.kind`: 'document' (the default) or 'graph' (a graph file, read the same way). */
export function pickDocument(root,options={}){
 if(!navigator.userActivation?.isActive)throw Error('Select a file from an explicit user action.');
 const kind=options?.kind==='graph'?'graph':'document',allowed=kindOf(kind);
 return new Promise((resolve,reject)=>{
  const input=document.createElement('input');input.type='file';input.hidden=true;
  input.accept=allowed.types.join(',')+allowed.accept;
  root.append(input);
  const finish=(value,error)=>{input.remove();error?reject(error):resolve(value);};
  input.addEventListener('cancel',()=>finish(null),{once:true});
  input.onchange=()=>{try{finish(documentFile(input.files?.[0],kind));}catch(error){finish(null,error);}};
  input.click();
 });
}
export async function readDocument(value){
 const file=held.get(String(value?.file||''));
 if(!file)throw Error('Choose the file again.');
 const part=Number(value?.part),parts=Math.ceil(file.size/DOCUMENT_PART);
 if(!Number.isInteger(part)||part<0||part>=parts)throw Error('That part of the file does not exist.');
 const bytes=new Uint8Array(await file.slice(part*DOCUMENT_PART,(part+1)*DOCUMENT_PART).arrayBuffer());
 let binary='';for(let at=0;at<bytes.length;at+=8192)binary+=String.fromCharCode(...bytes.subarray(at,at+8192));
 return {part,parts,content_base64:btoa(binary)};
}
export function dropDocument(value){return {dropped:held.delete(String(value?.file||''))};}
export function dropDocuments(){held.clear();outgoing.clear();}
const MEDIA={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.txt':'text/plain',
 '.md':'text/markdown','.markdown':'text/markdown','.csv':'text/csv'};
/** Documents a person pastes or drops into a view (D5): the same PDF, Word, text, Markdown and CSV files of up to 10 MB
 * that pickDocument takes, from that paste or drop only, beside its pictures (picture_file.mjs). Each is held here as a
 * chosen one is: the view gets a handle with its name, type, size and parts, and reads it with readDocument. Other files
 * are passed over; no path, browser handle or clipboard text crosses. At most `room` come from one event. */
export function holdDocuments(list,room){
 const files=[];
 for(const file of Array.from(list||[])){
  if(files.length>=room)break;
  if(/^image\//.test(file?.type||''))continue;
  const name=String(file?.name||'').toLowerCase(),type=Object.entries(MEDIA).find(([end])=>name.endsWith(end))?.[1];
  if(!type||!(file.size>0)||file.size>DOCUMENT_BYTES)continue;
  files.push({...documentFile(file),type,kind:'document'});
 }
 return files;
}
/** A file a view hands the person (D6): a PDF, Word, text, Markdown, CSV, calendar (.ics) or picture of up to 10 MB, which the view
 * writes here in parts of DOCUMENT_PART bytes (each part base64, so it fits a view value) and then offers. The frame
 * makes it one file and gives it to the container, which asks the person on its own card whether to save it; the view
 * learns only that it was offered. At most OFFERS_HELD are being written at once. */
const OFFERS={'application/pdf':['.pdf'],'application/vnd.openxmlformats-officedocument.wordprocessingml.document':['.docx'],'text/plain':['.txt'],
 'text/markdown':['.md','.markdown'],'text/csv':['.csv'],'text/calendar':['.ics'],'image/png':['.png'],'image/jpeg':['.jpg','.jpeg'],'image/webp':['.webp'],
 // What people attach to a message besides (AssetStorage's kinds): kept as they are, shown or saved by the container only.
 'image/gif':['.gif'],
 'application/vnd.openxmlformats-officedocument.presentationml.presentation':['.pptx'],
 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':['.xlsx'],
 'application/json':['.json'],
 'application/geo+json':['.geojson'],
 'application/vnd.apache.parquet':['.parquet'],
 'application/zip':['.zip'],
 'application/gzip':['.gz','.tgz'],
 'audio/mpeg':['.mp3'],
 'audio/wav':['.wav'],
 'audio/ogg':['.ogg','.oga'],
 'audio/webm':['.weba','.webm'],
 'audio/mp4':['.m4a','.mp4'],
 'video/mp4':['.mp4'],
 'video/webm':['.webm']};
export const OFFERS_HELD=2;
const outgoing=new Map();
export function newFile(value){
 const type=String(value?.type||''),ends=Object.hasOwn(OFFERS,type)?OFFERS[type]:null;
 if(!ends)throw Error('Offer a document, picture, sound, video, data or archive file of a known type.');
 let name=String(value?.name||'').replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069\/\\:]/g,' ').replace(/^[\s.]+/,'').trim().slice(0,150);
 if(!ends.some(end=>name.toLowerCase().endsWith(end)))name=(name||'file')+ends[0];
 const size=Number(value?.size);
 if(!Number.isInteger(size)||size<1||size>DOCUMENT_BYTES)throw Error('Offer a file of up to 10 MB.');
 if(outgoing.size>=OFFERS_HELD)outgoing.delete(outgoing.keys().next().value);
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
 const parts=Math.ceil(size/DOCUMENT_PART);outgoing.set(id,{name,type,size,parts:new Array(parts).fill(null)});
 return {file:id,parts,part_bytes:DOCUMENT_PART};
}
export function writeFile(value){
 const offer=outgoing.get(String(value?.file||''));
 if(!offer)throw Error('Start the file again.');
 const part=Number(value?.part);
 if(!Number.isInteger(part)||part<0||part>=offer.parts.length)throw Error('That part of the file does not exist.');
 let binary;try{binary=atob(String(value?.content_base64||''));}catch{throw Error('Send each part as base64.');}
 const expected=part<offer.parts.length-1?DOCUMENT_PART:offer.size-DOCUMENT_PART*(offer.parts.length-1);
 if(binary.length!==expected)throw Error('That part is not the size it should be.');
 offer.parts[part]=Uint8Array.from(binary,c=>c.charCodeAt(0));
 return {part};
}
/** The written file, once, for the frame to hand the container: every part must be there. */
export function finishFile(value){
 const id=String(value?.file||''),offer=outgoing.get(id);
 if(!offer)throw Error('Start the file again.');
 if(offer.parts.some(part=>!part))throw Error('Write every part of the file first.');
 outgoing.delete(id);
 return {name:offer.name,type:offer.type,size:offer.size,...(value?.open===true?{open:true}:{}),blob:new Blob(offer.parts,{type:offer.type})};
}
