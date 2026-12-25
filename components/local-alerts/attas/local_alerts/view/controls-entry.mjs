/* phemacast's declarative controls for this view's frame (release.py joins this module and what it imports into one
   plain script, before briefings.js and alerts.js): the alert and briefing forms in the detail pane are drawn with them,
   never with fields of their own. */
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';

// Where the person is in a form. The confined frame offers no document.activeElement, so the view keeps it itself from
// each field's own events: the field with the focus, and the one typed into until the form takes its text (change) or
// the person leaves it. A form isn't drawn again while they type in it (typing() in alerts.js and briefings.js). A
// drawing of the form that comes meanwhile waits (afterTyping) until the focus leaves the form's fields: a Tab or a click
// into the next field keeps it waiting, so that field keeps the focus. Only the form waits, never its buttons, so a press
// on Add alert or Read my words that ends the typing still lands.
// This only observes the fields the kit draws, and draws none; oninput is the confined frame's listener for the input
// event, the same as adding one.
let typed=null,focused=null;
const waiting=new Map(),watched=new WeakSet();
const connected=node=>{try{return !!node&&node.isConnected;}catch{return false;}};
function settle(){
 if(waiting.size)setTimeout(()=>{
  if(connected(typed)||connected(focused))return;
  const run=[...waiting.values()];waiting.clear();for(const fn of run)try{fn();}catch{}
 },0);
}
function draw(body,controls,options){
 const drawn=renderControls(body,controls,options);
 waiting.delete(body);  // drawn now: what waited for it is done
 for(const field of body.querySelectorAll('.data-view-control-input,.data-view-control-check input,.data-view-control-button')){
  if(watched.has(field))continue;watched.add(field);
  field.oninput=()=>{typed=field;};  // the kit sets no oninput of its own
  field.addEventListener('focus',()=>{focused=field;});
  field.addEventListener('change',()=>{if(typed===field)typed=null;});
  field.addEventListener('blur',()=>{if(typed===field)typed=null;if(focused===field)focused=null;settle();});
 }
 return drawn;
}
// Whether the person is typing in one of `parts` (a missing part is skipped), or is still in them while a drawing waits.
function typingIn(...parts){
 const inside=node=>connected(node)&&parts.some(part=>{if(!part)return false;try{return part.contains(node);}catch{return false;}});
 return inside(typed)||waiting.size>0&&inside(focused);
}
// Whether the cursor is in a field of a form, typed in or not.
const inForm=()=>connected(focused);
// Draw `part` again with `fn` once the person leaves the form; one waiting drawing for each part.
const afterTyping=(part,fn)=>{waiting.set(part,fn);};
globalThis.localAlertsControls=Object.freeze({renderControls:draw,typingIn,inForm,afterTyping});
