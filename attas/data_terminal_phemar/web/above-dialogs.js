/** A status line or toast stays in sight while the Terminal shows a dialog.
 * A dialog opened with showModal() is drawn in the top layer, above every z-index, and makes the rest of the page inert:
 * what is drawn outside it is hidden under it, and is neither clicked nor read out. So while such a dialog is open, each
 * node kept here is drawn inside the topmost one (as owner-busy.js draws its line inside a dialog), where it is not
 * inert, and as a manual popover, so it is in the top layer above that dialog and placed against the window by its own
 * styles, as with no dialog open, whatever the dialog's own transform or overflow. It goes back to <body>, as it was,
 * when that dialog closes or is taken away, and to <body> when it was taken away with whatever held it. A node kept only
 * while `shown()` holds (a toast while it shows) stays in <body> otherwise. Nothing moves while no dialog is open. */
const kept=new Map();  // node → shown()
const coming=new Map();  // node → what is to be written in it, once a frame has passed with it inside a dialog
const opened=new WeakMap();let count=0,observer=null;
const modal=dialog=>{try{return dialog.matches(':modal');}catch{return false;}};
const popovers=typeof HTMLElement==='function'&&typeof HTMLElement.prototype.showPopover==='function';
// A popover's own browser styles (centred, framed, scrolling) give way to the node's own: only what it doesn't set
// itself is reset, to what it has outside a popover. What it inherits on the page (its font and colour, from <body>) it
// keeps inside a dialog, instead of the dialog's: put() copies those from <body> as it moves it in. Everything here weighs
// nothing (:where), so the node's own rules win over it as they win over what it inherits; they also win over a dialog's
// rules for what it holds (`[role=status]`, `small`) by weighing as much as an id (#toast; workspace-loading.css).
const INHERITED=['color','font-family','font-size','font-style','font-weight','line-height','letter-spacing','word-spacing','text-align','text-transform','text-indent','white-space','direction'];
const STYLE=':where([data-above-dialogs][popover]){inset:auto;width:auto;height:auto;margin:0;border:0;padding:0;overflow:visible;background-color:transparent;'+
 INHERITED.map(name=>name+':var(--above-dialogs-'+name+')').join(';')+'}';
/** Each dialog opened is ranked in the order it opened, from what the observer recorded. */
function rank(records){
 for(const {type,target} of records)if(type==='attributes'&&target.localName==='dialog'&&target.open)opened.set(target,++count);
}
/** The modal dialog opened last that is still open, if any. */
function topmost(){
 let top=null;
 for(const dialog of document.querySelectorAll('dialog'))if(modal(dialog)&&(!top||(opened.get(dialog)||0)>=(opened.get(top)||0)))top=dialog;
 return top;
}
function put(node,host){
 if(node.parentNode!==host)host.append(node);  // a popover that moves stops showing
 if(!popovers)return;
 if(host===document.body){
  // Back on the page it inherits from <body> again: what was copied for the dialog goes.
  node.removeAttribute('popover');
  for(const name of INHERITED)node.style.removeProperty('--above-dialogs-'+name);
  if(!node.getAttribute('style'))node.removeAttribute('style');
  return;
 }
 const page=getComputedStyle(document.body);
 for(const name of INHERITED)node.style.setProperty('--above-dialogs-'+name,page.getPropertyValue(name));
 if(!node.hasAttribute('popover'))node.setAttribute('popover','manual');
 if(!node.matches(':popover-open'))node.showPopover();
}
function settle(){
 if(!document.body)return;
 // A dialog opened in this same task (a script that opens one and shows a toast at once) is still a pending record:
 // ranked first, so the toast goes into it and not under it.
 rank(observer.takeRecords());
 const top=topmost();
 // A node that was taken away with what held it (a dialog, or anything above one) comes back here too: put() draws
 // it again wherever it is not.
 for(const [node,shown] of kept)put(node,top&&(coming.has(node)||shown())?top:document.body);
 // What can change that: a dialog opens or closes, a kept node shows or hides, or a node, or anything holding it, is
 // taken away. Watched anew each time, so what no longer holds a node is no longer watched; the moves above are taken
 // first (only a dialog opening could matter in them), so they aren't seen again.
 rank(observer.takeRecords());
 observer.disconnect();
 observer.observe(document.documentElement,{subtree:true,attributes:true,attributeFilter:['open']});
 for(const node of kept.keys()){
  observer.observe(node,{attributes:true,attributeFilter:['class']});
  for(let holder=node.parentNode;holder&&holder!==document.documentElement;holder=holder.parentNode)observer.observe(holder,{childList:true});
 }
}
/** Keep `node` in sight over the Terminal's dialogs. Returns {place, release}: place() puts it where it belongs now
 * (code that shows it right after taking a dialog away calls it first); after release() it is left where it is. */
export function keepAboveDialogs(node,{shown=()=>true}={}){
 if(!node)return {place(){},release(){}};
 if(!observer){
  if(popovers&&!document.querySelector('style[data-above-dialogs]')){const style=document.createElement('style');style.dataset.aboveDialogs='true';style.textContent=STYLE;document.head.append(style);}
  observer=new MutationObserver(records=>{rank(records);settle();});
 }
 node.dataset.aboveDialogs='true';kept.set(node,shown);settle();
 return {place(){if(kept.has(node))settle();},release(){kept.delete(node);if(popovers&&node.matches(':popover-open'))node.hidePopover();}};
}
function flush(node){
 const writes=coming.get(node);if(!writes)return;
 writes.shift()();
 // Each next one in a frame of its own, so each is shown, and read out, before the next replaces it.
 if(writes.length)requestAnimationFrame(()=>flush(node));else coming.delete(node);
 settle();
}
/** Show something new in `node` (a toast's next words), so that a screen reader reads it: `write` puts it in. A kept
 * node goes where it will be read first, inside the topmost dialog; when it had to move there, `write` runs a frame later
 * (requestAnimationFrame), once the accessibility tree has it there, since words written on the inert page under a
 * dialog, or in the same moment it moves, might not be read out. Meanwhile it shows nothing new: a hidden toast stays
 * hidden, and one still showing keeps its last words, until `write` shows the new ones. What comes while one waits is
 * written after it, each a frame after the one before. A node not kept here, or that didn't move, is written at once. */
export function writeAboveDialogs(node,write){
 if(coming.has(node)){coming.get(node).push(write);return;}
 if(!node||!kept.has(node)){write();return;}
 const was=node.parentNode;
 coming.set(node,[write]);
 settle();
 if(node.parentNode===was||typeof requestAnimationFrame!=='function')flush(node);
 else requestAnimationFrame(()=>flush(node));
}
