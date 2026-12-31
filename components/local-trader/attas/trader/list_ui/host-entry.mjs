/** Trader View, served by every Trader, using only its mounted Phema's declared reference. */
import {openTraders} from './traders.mjs';

const bridge=globalThis.phemacastAgentView;
if(bridge){
 const root=document.querySelector('#trader-list');
 try{
  const view=openTraders(root,{bridge,context:bridge.context||{},onOpen:traders=>{
   globalThis.traderList=traders;
   // What an AI app may ask this view to do (list_view_release.py AI_ACTIONS); a host without `actions` skips this. A
   // view drawn again takes the actions over from the one before.
   for(const [name,fn] of Object.entries(traders.actions))
    try{bridge.actions?.handle?.(name,fn);}catch{}
   try{traders.handleActions(bridge.actions);}catch{}
  }});
  // A new theme or language in the Terminal reaches the open view without reloading it.
  document.addEventListener('phemacast:context',event=>view.setContext(event.detail||{}));
 }catch(error){const status=document.createElement('p');status.setAttribute('role','alert');status.textContent=error.message;root.replaceChildren(status);}
}
