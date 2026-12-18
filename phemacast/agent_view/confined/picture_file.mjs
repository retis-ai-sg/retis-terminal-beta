/** Pictures a person pastes or drops into a view (Alvin, 2026-12-09, for Local Chat's pictures): PNG, JPEG or WebP
 * files taken from that paste or drop only, held here in the frame. The view gets a handle with each file's name, type
 * and size, and reads it once, shrunk to a layout picture (frame.mjs readImage). No path, browser handle, clipboard
 * text or other file crosses; at most PICTURES_AT_ONCE come from one event and PICTURES_HELD are held. */
export const PICTURE_TYPES=['image/png','image/jpeg','image/webp'],PICTURES_AT_ONCE=4,PICTURES_HELD=8;
const held=new Map();
export function holdPictures(list){
 const files=[];
 for(const file of Array.from(list||[])){
  if(files.length>=PICTURES_AT_ONCE)break;
  if(!PICTURE_TYPES.includes(file?.type)||!(file.size>0))continue;
  if(held.size>=PICTURES_HELD)held.delete(held.keys().next().value);
  // crypto.randomUUID exists only in secure pages; random bytes work in every page the frame runs in.
  const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');held.set(id,file);
  files.push({file:id,name:String(file.name||'').replace(/[\u0000-\u001f]/g,'').slice(0,160),type:file.type,size:file.size,kind:'picture'});
 }
 return files;
}
/** The file a handle names, once: a second read asks for the picture again. */
export function takePicture(value){
 const id=String(value?.file||''),file=held.get(id);held.delete(id);
 if(!file)throw Error('Paste or drop the picture again.');
 return file;
}
export function dropPictures(){held.clear();}
