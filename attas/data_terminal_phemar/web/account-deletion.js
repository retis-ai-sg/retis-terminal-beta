import {terminalHeaders} from './terminal-session.js';
import {label,currentLocale} from './i18n.js';
import {clearSignedOut} from './window-signed-out.js';
// Settings → Plaza account → Delete account… (account_deletion.py; the same on every platform). Plaza's own page,
// opened like the sign-in page (on iPhone and iPad, in the app's sheet), asks for the password and deletes the account;
// this window then signs out and the Terminal removes the account's data on this device. Closing the page without
// deleting changes nothing.
const WAITING='terminal.account-deletion'; // this tab waits for a deletion (temporary UI state; the Terminal keeps the request)
let timer=null,checking=false;
async function post(path){
  const response=await fetch(path,{method:'POST',credentials:'same-origin',headers:terminalHeaders({'Content-Type':'application/json'}),
    body:'{}',cache:'no-store',signal:AbortSignal.timeout(20000)});
  let value={};try{value=await response.json();}catch{}
  if(!response.ok){
    const error=Error(typeof value.detail==='string'&&value.detail?value.detail:'Plaza could not open the account deletion page.');
    error.page=typeof value.page==='string'?value.page:'';throw error;
  }
  return value;
}
function waiting(on){try{if(on===undefined)return sessionStorage.getItem(WAITING)==='1';if(on)sessionStorage.setItem(WAITING,'1');else sessionStorage.removeItem(WAITING);}catch{}return false;}
const statusNode=()=>document.querySelector('[data-account-delete-status]');
// The message under the button. The panel draws itself again as its parts load (connected:settings), often while Plaza is
// asked, so the message is kept here and drawn with the panel (connected.js settingsHTML); a node kept from before the
// request may be gone by its answer. Settings opened again starts without the old one.
let message='';
function say(html){message=html;const status=statusNode();if(status)status.innerHTML=html;}
export function deletionStatusHTML(){if(!statusNode())message='';return message;}
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const withLanguage=address=>{try{const page=new URL(address);if(!/^https?:$/.test(page.protocol))return '';page.searchParams.set('lang',currentLocale());return page.href;}catch{return '';}};
const pageLink=(href,text)=>`<a href="${esc(href)}" target="_blank" rel="noopener">${label(text)}</a>`;
const enable=()=>document.querySelectorAll('[data-account-delete]').forEach(button=>button.disabled=false);
async function check(){
  if(checking)return;checking=true;clearTimeout(timer);
  try{
    const state=await post('/api/account/deletion/check');
    // 'none' while waiting: another tab of this window finished it.
    if(state.status==='deleted'||(state.status==='none'&&waiting())){
      waiting(false);
      if(state.status==='deleted'){say(label('Your account was deleted. Signing this window out…'));clearSignedOut();}
      location.reload();return;
    }
    if(state.status==='expired'){waiting(false);say(label('The deletion page expired. Choose Delete account… to start again.'));enable();return;}
    if(state.status==='pending')timer=setTimeout(check,2000);
  }catch{timer=setTimeout(check,5000);}
  finally{checking=false;}
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-account-delete]');if(!button||button.disabled)return;
  // Opened with the click itself, so a popup blocker lets it through (as window-signin.js does).
  const popup=window.open('about:blank','_blank');if(popup)popup.opener=null;
  button.disabled=true;say(label('Opening the deletion page…'));
  try{
    const {url}=await post('/api/account/deletion');
    const page=withLanguage(url);if(!page)throw Error('Plaza could not open the account deletion page.');
    if(popup&&!popup.closed)popup.location.href=page;
    say(pageLink(page,'Open the deletion page')+' · '+label('Confirm with your password there. Closing it without deleting changes nothing.'));
    waiting(true);timer=setTimeout(check,2000);
  }catch(error){
    if(popup&&!popup.closed)popup.close();
    // Plaza's own deletion page, where the person types the account and password.
    const page=error.page&&withLanguage(error.page);
    // A deletion made there reaches this Terminal when it next asks Plaza (account_deletion.py, DeletedAccountsCheck).
    say(label(error.message)+(page?' '+pageLink(page,'Open Plaza\'s own deletion page')+' · '+label('Type the account and password there. Once Plaza confirms the deletion, this Terminal removes what it keeps for the account; it asks at each sign-in and every hour.'):''));
    button.disabled=false;
  }
});
// Coming back to this window checks at once; a tab reloaded while waiting carries on.
if(typeof window!=='undefined'){addEventListener('focus',()=>{if(waiting())check();});if(waiting())check();}
