import {terminalHeaders} from './terminal-session.js';
import {label,currentLocale} from './i18n.js';
import {answerBody} from './failure-messages.js';
// When Plaza can't answer a sign-in (it is restarting or busy, or the connection dropped), the message also says what
// to do next.
const NEXT_STEP={'Plaza sign-in is unavailable.':'Try again in a few minutes. If it keeps happening, choose Problem report in Retis MAS Manager.',
  'Plaza sign-in timed out. Please try again.':'If it keeps happening, choose Problem report in Retis MAS Manager.'};
const nextStep=message=>NEXT_STEP[message]?' '+label(NEXT_STEP[message]):'';
export function addNextStep(node,message){if(node)node.insertAdjacentHTML('beforeend',nextStep(message));}
// Only Plaza's own sign-in page takes the Terminal's language; a provider's sign-in address is left as it is.
const withLanguage=url=>{try{const u=new URL(url);if(u.pathname!=='/client-signin')return url;u.searchParams.set('lang',currentLocale());return u.href;}catch{return url;}};
// The sign-in under way: '' for none, or which of the panel's buttons began it ('session', 'alternate'), or 'choice' for
// one of the choices in its message. And the message under the buttons. The panel draws itself again as its parts load
// (connected:settings), often just after the click, so both are kept here and drawn with the panel (connected.js
// settingsHTML); a node kept from the click may be gone by Plaza's answer.
let pending='',message='',timer;
// An account that signed in either way (here or with the typed form, password-signin.js): its workspace is 'loading', or
// 'failed' to load. '' otherwise.
let adopting='';
const statusNode=()=>document.querySelector('[data-window-signin-status]');
function say(html){message=html;const status=statusNode();if(status)status.innerHTML=html;}
function done(){pending='';document.querySelectorAll('[data-window-signin]').forEach(button=>button.disabled=false);}
// For the panel being drawn: it stays the sign-in panel until the account's workspace has loaded, so a message to select
// Sign in again keeps its button. Settings opened again starts without an old message.
export function windowSignIn(){
  if(!statusNode()){if(!pending)message='';if(adopting==='failed')adopting='';}
  return {pending,message,unfinished:!!(pending||message||adopting)};
}
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let activateSession=null;
// The Terminal owns its UI lifecycle. Auxiliary pages may still navigate after
// authentication, but the main workspace must adopt the session in place.
export function onWindowSignIn(activate){activateSession=activate;}
// Finish any window sign-in the same way: load the account workspace and close the dialog.
export async function activateWindowSession(){
  adopting='loading';
  try{if(activateSession)await activateSession();else location.reload();adopting='';}
  catch(error){adopting='failed';throw error;}
}
async function confirmedSession(){
  try{
    const response=await fetch('/api/auth/window-signin/status',{credentials:'same-origin',headers:terminalHeaders(),cache:'no-store',signal:AbortSignal.timeout(5000)});
    return response.ok?(await response.json()).status:null;
  }catch{return null;}
}
async function completeSignIn(){
  clearTimeout(timer);
  say(label('Signed in. Loading your workspace…'));
  try{
    await activateWindowSession();message='';
  }catch{
    // A saved cookie is not a rendered account. Keep the dialog actionable if
    // bootstrap/restoration fails; retry can adopt the already signed-in user.
    say(label(await confirmedSession()==='signed-in'?'Signed in, but the workspace could not load. Select Sign in to retry.':'Sign-in status could not be confirmed. Please retry.'));
  }finally{done();}
}
async function request(path,payload={}){
  const response=await fetch(path,{method:'POST',credentials:'same-origin',
    headers:terminalHeaders({'Content-Type':'application/json'}),body:JSON.stringify(payload),cache:'no-store',signal:AbortSignal.timeout(20000)})
    .catch(error=>{if(error.name==='TimeoutError')throw Error('Plaza sign-in timed out. Please try again.');throw error;});
  // A failure that isn't JSON (the Terminal's own plain-text error) reads as a sentence, not the browser's parse error
  // (WebKit's "The string did not match the expected pattern.").
  const body=await answerBody(response);if(!response.ok)throw Error(body.detail||'Plaza sign-in is unavailable.');return body;
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-window-signin]');if(!button||pending)return;
  if(!statusNode())return;
  button.disabled=true;clearTimeout(timer);
  // Open synchronously with the user's click so popup blockers do not turn
  // delegated sign-in into a second link the user has to discover.
  const alternate=button.hasAttribute('data-alternate')||!!button.dataset.provider;
  const popup=alternate?window.open('about:blank','_blank'):null;if(popup)popup.opener=null;
  pending=button.closest('[data-window-signin-status]')?'choice':alternate?'alternate':'session';
  say(label(alternate?'Opening sign-in…':'Checking your existing Plaza session…'));
  async function poll(){
    if(!statusNode()){done();return;} // Settings was closed
    try{
      const state=await request('/api/auth/window-signin/poll');
      if(state.status==='signed-in'){completeSignIn();return;}
      if(['authorization_pending','slow_down'].includes(state.status)){timer=setTimeout(poll,(state.interval||5)*1000);return;}
      say(label(state.status==='access_denied'?'Plaza sign-in was declined.':state.status==='expired_token'?'This sign-in request expired. Please start again.':'Sign-in status could not be confirmed. Please retry.'));done();
    }catch(error){if(await confirmedSession()==='signed-in'){completeSignIn();return;}say(label(error.message)+nextStep(error.message));done();}
  }
  try{
    const state=await request('/api/auth/window-signin',button.dataset.provider?{provider:button.dataset.provider}:{reuse:!alternate,...(button.dataset.reuseWindow?{sourceWindow:button.dataset.reuseWindow}:{})});
    if(state.status==='signed-in'){completeSignIn();return;}
    if(state.status==='choose-account'){
      say(label('Choose an account to reuse.')+state.accounts.map(account=>`<button type="button" class="button" data-window-signin data-reuse-window="${esc(account.window)}">${esc(account.name)}</button>`).join(''));
      done();return;
    }
    if(state.status==='reuse-session'){
      const frame=document.createElement('iframe');frame.hidden=true;frame.src=state.ssoUrl;frame.dataset.previewExclude='';
      const origin=new URL(state.ssoUrl).origin;
      let timeout,retry,finished=false,ready=false;
      const cleanup=()=>{finished=true;clearTimeout(timeout);clearInterval(retry);removeEventListener('message',receive);frame.remove();};
      const fallback=async(reason='Your Plaza session could not be reused. Select Sign in to continue.')=>{
        if(finished)return;cleanup();
        say(label('Checking sign-in result…'));
        const verified=await confirmedSession();
        if(verified==='signed-in'){completeSignIn();return;}
        // Approval may have completed even if the frame's reply was lost.
        try{const result=await request('/api/auth/window-signin/poll');if(result.status==='signed-in'){completeSignIn();return;}}catch{}
        say(label(verified===null?'Sign-in status could not be confirmed. Please retry.':reason)+` <button type="button" class="button" data-window-signin data-alternate>${label('Sign in')}</button>`);done();
      };
      const send=()=>{if(!finished&&frame.isConnected)frame.contentWindow.postMessage({type:'plaza-client-sso',code:state.userCode,nonce:state.nonce},origin);};
      const start=()=>{if(finished)return;send();if(ready)return;ready=true;clearTimeout(timeout);timeout=setTimeout(()=>fallback('Plaza session verification timed out. Your session may still be active. Please retry.'),20000);retry=setInterval(send,1000);};
      const receive=event=>{
        if(event.origin!==origin||event.source!==frame.contentWindow)return;
        if(event.data?.type==='plaza-client-sso-ready'){start();return;}
        if(event.data?.type!=='plaza-client-sso'||event.data.nonce!==state.nonce)return;
        if(event.data.status==='approved'){
          cleanup();say(label('Completing sign-in…'));
          // Plaza returns the approval to this Terminal; hand its ticket to the server before polling.
          let target=null;try{target=event.data.redirect?new URL(event.data.redirect):null;}catch{}
          if(target&&target.origin===location.origin&&target.pathname==='/api/auth/window-signin/return')
            fetch(target.pathname+target.search,{credentials:'same-origin',cache:'no-store'}).catch(()=>{}).finally(poll);
          else poll();
        }
        else fallback(event.data.reason==='storage-unavailable'?'The browser blocked access to the Plaza session. Use provider sign-in to continue.':event.data.reason==='no-active-session'?'No active session was found at this Plaza address. Select Sign in to continue.':undefined);
      };
      // The ready message handles initial-load races; onload supports older
      // Plazas. Repeated messages are safe: Plaza accepts the request only once.
      addEventListener('message',receive);frame.onload=start;
      timeout=setTimeout(()=>fallback('The Plaza session connection timed out before verification. Please retry.'),20000);document.body.append(frame);return;
    }
    if(state.status==='choose-provider'){
      if(popup&&!popup.closed)popup.close();
      say(label('Choose a sign-in provider.')+state.providers.map(provider=>`<button type="button" class="button" data-window-signin data-provider="${esc(provider)}">${esc(provider)}</button>`).join(''));
      done();return;
    }
    // Plaza's sign-in page, and the sign-up and emails it leads to, use the Terminal's language.
    const page=withLanguage(state.authorizationUrl);
    if(popup&&!popup.closed)popup.location.href=page;
    say(`<a href="${esc(page)}" target="_blank" rel="noopener">${label('Sign in')}</a> · ${label('Waiting for this window’s sign-in.')}`);
    timer=setTimeout(poll,(state.interval||5)*1000);
  }catch(error){
    if(popup&&!popup.closed)popup.close();
    say(label('Checking sign-in result…'));
    if(await confirmedSession()==='signed-in'){completeSignIn();return;}
    say(label(error.message==='Plaza sign-in timed out. Please try again.'?'Sign-in status could not be confirmed. Please retry.':error.message)+nextStep(error.message));done();
  }
});
