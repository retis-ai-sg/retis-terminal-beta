/** A bare Terminal address, in a browser where more than one account is signed in, asks which window to open
 * (Alvin chose "Ask which window", 2026-12-15). Each account signed in to this browser is listed by
 * its name, with its idle windows by their own names (never their ids) and a new window for it. The Terminal names
 * only the accounts already signed in to this browser with its key (window_auth.py resumable_windows); a window keeps
 * its own account, and nothing crosses accounts. With one account signed in, nothing asks (terminal-session.js).
 *
 * It is drawn before any window is signed in, so it reads in the language of the window used last, or this
 * installation's. Resolves with {window} for an idle window, or {source} for a new window of an account ('' for the
 * account that signed in last, whose new window restores its login as before). */
import {translate,validLocale,currentLocale} from './i18n.js';
import {displayDateTime} from './time-display.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// The account as the Terminal names it elsewhere (connected.js accountName): its name with its Plaza username.
const accountName=a=>{const name=String(a?.name||''),username=String(a?.username||'');return username&&name&&username!==name?`${name} (${username})`:name||username;};
/** Why the chooser shows again: the window chosen was just opened in another tab. */
export const TAKEN='taken';

export function openWindowChooser({accounts=[],available=new Set(),language,note=''}={}){
 const lang=validLocale(language)?language:currentLocale(),say=(key,...args)=>esc(translate(lang,key,...args));
 const windowRow=w=>{
  const browsers=(w.workspaces||[]).reduce((total,s)=>total+(Number(s.browsers)||0),0);
  const summary=[w.lastUsed?say('Last used {0}',displayDateTime(w.lastUsed)):'',
   ...(w.workspaces||[]).map(s=>esc(s.name==='Research desk'?translate(lang,'Research desk'):s.name)),
   (w.workspaces||[]).length?(browsers===1?say('1 browser'):say('{0} browsers',browsers)):''].filter(Boolean).join(' · ');
  return `<li><button type="button" class="window-chooser-window" data-window="${esc(w.window)}"><strong>${w.name?esc(w.name):say('Unnamed window')}</strong>${summary?`<small>${summary}</small>`:''}</button></li>`;
 };
 const accountHTML=(account,index)=>{
  const idle=(account.windows||[]).filter(w=>available.has(w.window));
  return `<section class="window-chooser-account" aria-labelledby="window-chooser-account-${index}"><h3 id="window-chooser-account-${index}">${esc(accountName(account))}</h3>
   ${idle.length?`<ul class="window-chooser-list">${idle.map(windowRow).join('')}</ul>`:`<p class="window-chooser-empty">${say('No idle windows.')}</p>`}
   <button type="button" class="button window-chooser-new" data-new-window="${index}">${say('New Terminal window')}</button></section>`;
 };
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='window-chooser';dialog.lang=lang;dialog.dataset.uiLocale=lang;
  dialog.setAttribute('aria-labelledby','window-chooser-title');
  dialog.innerHTML=`<header class="window-chooser-header"><h2 id="window-chooser-title">${say('Open which window?')}</h2><small>${say('More than one account is signed in to this browser. Choose a window, or open a new one for an account.')}</small></header>
   ${note===TAKEN?`<p class="window-chooser-note" role="alert">${say('That window just opened in another tab. Choose again.')}</p>`:''}
   <div class="window-chooser-body">${accounts.map(accountHTML).join('')}</div>`;
  // Nothing opens until a window is chosen: Escape doesn't close it.
  dialog.addEventListener('cancel',event=>event.preventDefault());
  dialog.addEventListener('click',event=>{
   const chosen=event.target.closest?.('[data-window],[data-new-window]');if(!chosen)return;
   const value=chosen.hasAttribute('data-window')?{window:chosen.dataset.window}:{source:String(accounts[Number(chosen.dataset.newWindow)]?.source||'')};
   dialog.close();dialog.remove();resolve(value);
  });
  document.body.append(dialog);dialog.showModal();
  dialog.querySelector('[data-window],[data-new-window]')?.focus();
 });
}
