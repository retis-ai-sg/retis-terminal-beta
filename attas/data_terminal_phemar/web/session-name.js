// A Terminal window's own name, and what acts on the window as a whole. Each browser tab is one Terminal window, with
// its own workspaces (工作區), keys, theme and name; the name is saved in the window's settings and shown in the top bar
// and the browser tab, so several Terminal windows can be told apart. Alvin, 2026-11-27: Terminal windows are opened
// from the top bar or Settings, never from the workspace dialog, so a window and a workspace are not mixed up.
import {ui as uiHTML,t,attribute,setUIText} from './i18n.js';
import {runtime,api} from './connected.js';
import {reopenTabsButtonHTML} from './reopen-tabs.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// The tab is titled by the window's own name alone (Alvin, 2026-12-16: "the name in task bar icon should remove Retis
// Terminal"; a Phema's own window adds the Phema's name after it, app.js applyRetisTitle). A window with no name is
// titled by the product: "Retis Terminal", the Terminal's own name in every build (Alvin, 2026-12-02: "1 Name").
const PRODUCT_TITLE='Retis Terminal';
// A package that names its Terminal otherwise puts that name in an unnamed window's title. The old default name, from a
// package built before, counts as none.
const product=()=>{const value=typeof runtime.product==='string'?runtime.product.trim():'';return value&&value!=='Data Terminal'?value:'';};

export function sessionName(){const value=runtime.settings?.preferences?.sessionName;return typeof value==='string'?value.trim():'';}

/** The buttons that act on Terminal windows: a new one, or one closed earlier (reopen-tabs.js). */
export function windowActionsHTML(){
 return uiHTML`<a class="button" href="./?new-window" target="_blank" rel="noopener" data-new-terminal>New Terminal window</a>${reopenTabsButtonHTML()}`;
}

/** The top bar's window name; it opens the window's menu. */
export function sessionNameTagHTML(){
 const name=sessionName();
 return uiHTML`<span class="window-menu" data-window-menu><button type="button" class="session-name" data-window-menu-toggle aria-haspopup="true" aria-expanded="false" ${attribute('title','Terminal window')}><span data-session-name-label ${name?'':'hidden'}>${esc(name)}</span><span data-session-unnamed ${name?'hidden':''}>Unnamed window</span></button><span class="window-menu-list" data-window-menu-list hidden>${windowActionsHTML()}<button type="button" class="button" data-action="settings">Terminal window settings</button></span></span>`;
}

function closeWindowMenus(except=null){
 document.querySelectorAll('[data-window-menu]').forEach(menu=>{
  if(menu===except)return;
  const list=menu.querySelector('[data-window-menu-list]');if(list)list.hidden=true;
  menu.querySelector('[data-window-menu-toggle]')?.setAttribute('aria-expanded','false');
 });
}
document.addEventListener('click',event=>{
 const toggle=event.target.closest?.('[data-window-menu-toggle]'),menu=toggle?.closest('[data-window-menu]');
 if(menu){
  const list=menu.querySelector('[data-window-menu-list]'),open=list.hidden;
  closeWindowMenus(menu);list.hidden=!open;toggle.setAttribute('aria-expanded',String(open));return;
 }
 // A choice in the menu, or a click anywhere else, closes it.
 closeWindowMenus();
});
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeWindowMenus();});

export function applySessionName(){
 const name=sessionName(),title=document.querySelector('title');
 if(title){
  const own=name||product();
  // A name is not translated. The Terminal's own name keeps its message key, so a language change redraws it.
  if(own){delete title.dataset.uiKey;delete title.dataset.uiArgs;title.textContent=own;}
  else{title.dataset.uiKey=PRODUCT_TITLE;title.dataset.uiArgs='[]';title.textContent=t(PRODUCT_TITLE);}
 }
 document.querySelectorAll('[data-session-name-label]').forEach(node=>{node.textContent=name;node.hidden=!name;});
 document.querySelectorAll('[data-session-unnamed]').forEach(node=>{node.hidden=!!name;});
 document.dispatchEvent(new CustomEvent('session-name:applied'));
}

export function sessionNameSettingsHTML(){
 return uiHTML`<form class="session-name-setting" data-session-name-form><h3>Terminal window name</h3><div class="session-name-row"><input name="sessionName" maxlength="60" value="${esc(sessionName())}" ${attribute('aria-label','Terminal window name')} ${attribute('placeholder','e.g. Morning research')}><button class="button" type="submit">Save name</button></div><small>Shown in the title bar and the browser tab.</small><p data-session-name-feedback role="status"></p></form>`;
}

document.addEventListener('submit',async event=>{
 const form=event.target.closest?.('[data-session-name-form]');if(!form)return;
 event.preventDefault();event.stopImmediatePropagation();
 const feedback=form.querySelector('[data-session-name-feedback]'),button=form.querySelector('[type="submit"]');
 button.disabled=true;
 try{
  const saved=await api('/api/settings',{method:'PUT',body:{sessionName:form.elements.sessionName.value}});
  runtime.settings.preferences={...runtime.settings.preferences,sessionName:saved.sessionName||''};
  form.elements.sessionName.value=sessionName();applySessionName();document.dispatchEvent(new CustomEvent('session-name:saved'));setUIText(feedback,'Saved.');
 }catch(error){feedback.textContent=error.message;}finally{button.disabled=false;}
},true);
