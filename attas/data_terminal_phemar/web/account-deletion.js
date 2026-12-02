import {terminalHeaders} from './terminal-session.js';
import {t,setUIText,currentLocale} from './i18n.js';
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
  if(!response.ok)throw Error(typeof value.detail==='string'&&value.detail?value.detail:'Plaza could not open the account deletion page.');
  return value;
}
function waiting(on){try{if(on===undefined)return sessionStorage.getItem(WAITING)==='1';if(on)sessionStorage.setItem(WAITING,'1');else sessionStorage.removeItem(WAITING);}catch{}return false;}
const statusNode=()=>document.querySelector('[data-account-delete-status]');
const enable=()=>document.querySelectorAll('[data-account-delete]').forEach(button=>button.disabled=false);
async function check(){
  if(checking)return;checking=true;clearTimeout(timer);
  try{
    const state=await post('/api/account/deletion/check');
    // 'none' while waiting: another tab of this window finished it.
    if(state.status==='deleted'||(state.status==='none'&&waiting())){
      waiting(false);const status=statusNode();
      if(state.status==='deleted'){if(status)setUIText(status,'Your account was deleted. Signing this window out…');clearSignedOut();}
      location.reload();return;
    }
    if(state.status==='expired'){waiting(false);const status=statusNode();if(status)setUIText(status,'The deletion page expired. Choose Delete account… to start again.');enable();return;}
    if(state.status==='pending')timer=setTimeout(check,2000);
  }catch{timer=setTimeout(check,5000);}
  finally{checking=false;}
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-account-delete]');if(!button||button.disabled)return;
  const status=button.parentElement.querySelector('[data-account-delete-status]');
  // Opened with the click itself, so a popup blocker lets it through (as window-signin.js does).
  const popup=window.open('about:blank','_blank');if(popup)popup.opener=null;
  button.disabled=true;if(status)setUIText(status,'Opening the deletion page…');
  try{
    const {url}=await post('/api/account/deletion');
    const page=new URL(url);page.searchParams.set('lang',currentLocale());
    if(popup&&!popup.closed)popup.location.href=page.href;
    if(status){
      status.replaceChildren();
      const link=document.createElement('a');link.href=page.href;link.target='_blank';link.rel='noopener';setUIText(link,'Open the deletion page');
      const note=document.createElement('span');setUIText(note,'Confirm with your password there. Closing it without deleting changes nothing.');
      status.append(link,' · ',note);
    }
    waiting(true);timer=setTimeout(check,2000);
  }catch(error){
    if(popup&&!popup.closed)popup.close();
    if(status)status.textContent=t(error.message);
    button.disabled=false;
  }
});
// Coming back to this window checks at once; a tab reloaded while waiting carries on.
if(typeof window!=='undefined'){addEventListener('focus',()=>{if(waiting())check();});if(waiting())check();}
