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
const held=new Map();
export function documentFile(file){
 if(!file)return null;
 const name=String(file.name).replace(/[\u0000-\u001f]/g,'').slice(0,160);
 if(!DOCUMENT_TYPES.some(type=>name.toLowerCase().endsWith(type)))throw Error('Choose a PDF, Word (.docx), text, Markdown or CSV file.');
 if(!(file.size>0)||file.size>DOCUMENT_BYTES)throw Error('Choose a file up to 10 MB.');
 if(held.size>=DOCUMENT_HELD)held.delete(held.keys().next().value);
 // crypto.randomUUID exists only in secure pages; random bytes work in every page the frame runs in.
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');held.set(id,file);
 return {file:id,name,size:file.size,parts:Math.ceil(file.size/DOCUMENT_PART)};
}
export function pickDocument(root){
 if(!navigator.userActivation?.isActive)throw Error('Select a file from an explicit user action.');
 return new Promise((resolve,reject)=>{
  const input=document.createElement('input');input.type='file';input.hidden=true;
  input.accept=DOCUMENT_TYPES.join(',')+',application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown,text/csv';
  root.append(input);
  const finish=(value,error)=>{input.remove();error?reject(error):resolve(value);};
  input.addEventListener('cancel',()=>finish(null),{once:true});
  input.onchange=()=>{try{finish(documentFile(input.files?.[0]));}catch(error){finish(null,error);}};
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
export function dropDocuments(){held.clear();}
