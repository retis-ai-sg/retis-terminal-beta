// Draws a part of the page again from new markup without replacing the form control the person is using.
// A redraw that replaced an open dropdown closed it, and a pick made just then was lost with the old node: its `change`
// never reached the document's listeners. Everything around that control is replaced as before. The control itself, and
// each element holding it, stays; those take the new attributes. Where the new markup differs around the control in a
// way that can't be matched up, that part waits and is drawn again once focus leaves the control.
// A part that fills itself in once drawn (data-fills-itself: the Plaza sign-in panel, terminal-connection.js) starts
// empty in every new markup, so a redraw would throw away its state, what was typed in it and its messages. While the
// new markup has that part too, it stays as it is, in place, and everything around it is drawn again.

const CONTROL='select,input,textarea';
const deferred=new WeakSet();

// A status line or toast drawn inside a dialog while it shows over it (above-dialogs.js marks each data-above-dialogs)
// isn't the dialog's own markup: a redraw leaves it where it is, and matches up only the dialog's own children.
const own=node=>!(node.nodeType===1&&node.hasAttribute('data-above-dialogs'));
const parse=markup=>{const template=document.createElement('template');template.innerHTML=markup;return template.content;};
const usedControl=root=>{const active=document.activeElement;return active&&active!==root&&root.contains(active)&&active.matches(CONTROL)?active:null;};
const sameKind=(a,b)=>a.nodeType===b.nodeType&&a.nodeName===b.nodeName;
const FILLED='[data-fills-itself]';
const filledPart=node=>node.nodeType===1&&node.matches(FILLED)?node:node.querySelector?.(FILLED)||null;
// A details row the person opened stays open.
function takeAttributes(node,next){
 for(const {name} of [...node.attributes])if(name!=='open'&&!next.hasAttribute(name))node.removeAttribute(name);
 for(const {name,value} of [...next.attributes])if(name!=='open'&&node.getAttribute(name)!==value)node.setAttribute(name,value);
}
// Draw `next` around the part of `node` that fills itself in, which is never moved: a click under way in it still lands.
// False, and nothing changed, when only one of them has the part, or the elements holding it differ.
function drawAround(node,next){
 const part=filledPart(node),start=filledPart(next);
 if(!part||!start)return false;
 const steps=[];
 for(let held=part,fresh=start;;held=held.parentNode,fresh=fresh.parentNode){
  if(held===node||fresh===next){if(held!==node||fresh!==next)return false;break;}
  if(!sameKind(held,fresh))return false;
  steps.push([held,fresh]);
 }
 for(const [held,fresh] of steps){
  const parent=held.parentNode,all=[...fresh.parentNode.childNodes],at=all.indexOf(fresh);
  for(const child of [...parent.childNodes])if(child!==held&&own(child))child.remove();
  held.before(...all.slice(0,at));held.after(...all.slice(at+1));
  if(held!==part)takeAttributes(held,fresh);
 }
 return true;
}
// Whether `child` is or holds that part, and `fresh` could be drawn around it.
function keepFilled(child,fresh){
 if(child.nodeType!==1)return false;
 if(child.matches(FILLED))return fresh.matches(FILLED);
 if(!drawAround(child,fresh))return false;
 takeAttributes(child,fresh);return true;
}
// Whether all of `next` went in: false when something around the control was kept as it was.
function patch(node,next,control){
 const old=[...node.childNodes].filter(own),fresh=[...next.childNodes];
 if(old.length!==fresh.length||old.some((child,i)=>!sameKind(child,fresh[i])))return false;
 let complete=true;
 old.forEach((child,i)=>{
  if(child===control){takeAttributes(child,fresh[i]);if(child.innerHTML!==fresh[i].innerHTML)complete=false;}
  else if(child.nodeType===1&&child.contains(control)){takeAttributes(child,fresh[i]);complete=patch(child,fresh[i],control)&&complete;}
  else if(!keepFilled(child,fresh[i]))child.replaceWith(fresh[i]);
 });
 return complete;
}

/**
 * Replace the children of `root` with `markup` (a string, or an element whose children are taken), keeping the focused
 * form control and the elements holding it. `again` gives fresh markup when focus leaves, for a part that had to wait.
 */
export function redrawKeepingFocus(root,markup,again){
 const next=typeof markup==='string'?parse(markup):markup;
 const control=usedControl(root);
 if((!control||filledPart(root)?.contains(control))&&drawAround(root,next))return true; // around the part that fills itself in
 if(!control){for(const child of [...root.childNodes])if(own(child))child.remove();root.prepend(...next.childNodes);return true;}
 if(patch(root,next,control))return true;
 if(again&&!deferred.has(root)){
  deferred.add(root);
  root.addEventListener('focusout',function left(){
   // The next element takes focus after focusout; look once it has.
   setTimeout(()=>{
    if(usedControl(root)===control)return;
    root.removeEventListener('focusout',left);deferred.delete(root);
    if(root.isConnected){const markup=again();if(markup!=null)redrawKeepingFocus(root,markup,again);}
   });
  });
 }
 return false;
}
