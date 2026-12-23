// Draws a part of the page again from new markup without replacing the form control the person is using.
// A redraw that replaced an open dropdown closed it, and a pick made just then was lost with the old node: its `change`
// never reached the document's listeners. Everything around that control is replaced as before. The control itself, and
// each element holding it, stays; those take the new attributes. Where the new markup differs around the control in a
// way that can't be matched up, that part waits and is drawn again once focus leaves the control.

const CONTROL='select,input,textarea';
const deferred=new WeakSet();

// A status line or toast drawn inside a dialog while it shows over it (above-dialogs.js marks each data-above-dialogs)
// isn't the dialog's own markup: a redraw leaves it where it is, and matches up only the dialog's own children.
const own=node=>!(node.nodeType===1&&node.hasAttribute('data-above-dialogs'));
const parse=markup=>{const template=document.createElement('template');template.innerHTML=markup;return template.content;};
const usedControl=root=>{const active=document.activeElement;return active&&active!==root&&root.contains(active)&&active.matches(CONTROL)?active:null;};
const sameKind=(a,b)=>a.nodeType===b.nodeType&&a.nodeName===b.nodeName;
// A details row the person opened stays open.
function takeAttributes(node,next){
 for(const {name} of [...node.attributes])if(name!=='open'&&!next.hasAttribute(name))node.removeAttribute(name);
 for(const {name,value} of [...next.attributes])if(name!=='open'&&node.getAttribute(name)!==value)node.setAttribute(name,value);
}
// Whether all of `next` went in: false when something around the control was kept as it was.
function patch(node,next,control){
 const old=[...node.childNodes].filter(own),fresh=[...next.childNodes];
 if(old.length!==fresh.length||old.some((child,i)=>!sameKind(child,fresh[i])))return false;
 let complete=true;
 old.forEach((child,i)=>{
  if(child===control){takeAttributes(child,fresh[i]);if(child.innerHTML!==fresh[i].innerHTML)complete=false;}
  else if(child.nodeType===1&&child.contains(control)){takeAttributes(child,fresh[i]);complete=patch(child,fresh[i],control)&&complete;}
  else child.replaceWith(fresh[i]);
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
