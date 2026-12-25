/** Copies plain text to the clipboard, right after the person's own press in the view (frame.mjs checks the press). The
 * frame only writes: it never reads the clipboard, and the view learns only whether the copy was made. */
export const COPY_CHARS=20000;
export async function copyText(value){
 const text=String(value??'').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g,'');
 if(!text||text.length>COPY_CHARS)throw Error('Copy at most 20,000 characters of text.');
 let set=false;
 const write=event=>{event.preventDefault();event.stopImmediatePropagation();event.clipboardData.setData('text/plain',text);set=true;};
 // A selection is needed by some browsers for the copy event to fire at all; the element is gone again at once.
 const holder=document.createElement('textarea'),before=document.activeElement;holder.value=text;holder.setAttribute('aria-hidden','true');
 Object.assign(holder.style,{position:'fixed',left:'-9999px',top:'0',opacity:'0'});document.body.append(holder);
 document.addEventListener('copy',write,true);
 try{holder.focus({preventScroll:true});holder.select();if(!document.execCommand('copy')||!set)throw Error('The browser or app did not copy it.');}
 finally{document.removeEventListener('copy',write,true);holder.remove();before?.focus?.({preventScroll:true});}
 return {copied:true};
}
