import {terminalHeaders} from './terminal-session.js';
import {t,label,setUIText,currentLocale} from './i18n.js';
import {activateWindowSession,addNextStep} from './window-signin.js';
import {passwordForm} from './password-signin.js';
import {signedOutNote} from './window-signed-out.js';
import {answerBody,requestFailure} from './failure-messages.js';
// Installation credentials stay in the loopback server's encrypted vault.
let busy=false,timer=null;
// One button signs in: it starts this Terminal's request and opens Plaza in a new tab at once. Only the window
// that chose it signs itself in once Plaza approves; other windows still choose Sign in. The mark is this tab's
// own, discardable UI state.
const WANT='plaza-signin-wanted';
// The mark signs this window in only when Plaza approves a request this page saw still open. A
// mark left from an earlier request, or one set while this Terminal was already approved, signs nobody in: Sign in
// names its account, and Use another account opens the form.
const OPEN=['draft','pending','scheduled'];
let waited=false;
const wanted=()=>{try{const at=Number(sessionStorage.getItem(WANT));return !!at&&Date.now()-at<86400000;}catch{return false;}};
const want=on=>{waited=false;try{on?sessionStorage.setItem(WANT,String(Date.now())):sessionStorage.removeItem(WANT);}catch{}};
// The tab opens inside the click, before Plaza answers, so a pop-up blocker lets it through.
let plazaTab=null;
function openPlazaTab(){try{const tab=window.open('about:blank','_blank');if(tab)tab.opener=null;return tab;}catch{return null;}}
// Plaza's trust page opens in the Terminal's language.
const withLanguage=url=>{try{const u=new URL(url);u.searchParams.set('lang',currentLocale());return u.href;}catch{return url;}};
async function api(path,body,method='POST') {
  const response=await fetch(path,{method,credentials:'same-origin',headers:terminalHeaders({'Content-Type':'application/json'}),body:body===undefined?undefined:JSON.stringify(body),cache:'no-store'});
  // A failure that isn't JSON reads as a sentence, not the browser's parse error.
  const data=await answerBody(response);
  if(!response.ok)throw Error(data.detail||'Connection unavailable.');
  return data;
}
// The panel's renders share one live Plaza check, so Plaza is asked once.
let latest=null;   // {state, at} after a live check, or {promise} while one is running
const fresh=()=>!!latest&&!latest.promise&&Date.now()-latest.at<15000;
function liveStatus(force){
  if(latest?.promise)return latest.promise;
  if(!force&&fresh())return Promise.resolve(latest.state);
  const promise=api('/api/auth/connect/status',undefined,'GET').then(state=>{latest={state,at:Date.now()};return state;},error=>{latest=null;throw error;});
  latest={promise};return promise;
}
// A Plaza approves a new Terminal at once when somebody signs in, so signing in is the only step. The other stages show
// where a Plaza's owner approves each Terminal, or ended this one's access.
const REQUEST=['not-requested','rejected','cancelled','revoked','expired'];
const STAGES={
  'not-requested':{title:'Sign in to use {0}',text:'Sign in with your {0} account, or create one.',action:'Sign in to {0}'},
  rejected:{step:'Step 1 of 3 · Request access',title:'The Plaza owner declined your request',text:'Request access again if you still need it.',action:'Sign in to {0}'},
  cancelled:{step:'Step 1 of 3 · Request access',title:'Your request was cancelled',text:'Request access again if you still need it.',action:'Sign in to {0}'},
  revoked:{step:'Step 1 of 3 · Request access',title:'The Plaza owner revoked this Terminal’s access',text:'Request access again to reconnect.',action:'Sign in to {0}'},
  expired:{step:'Step 1 of 3 · Request access',title:'This Terminal’s access expired',text:'Request access again to reconnect.',action:'Sign in to {0}'},
  draft:{step:'Step 1 of 3 · Finish on Plaza',title:'Finish signing in on {0}',text:'Finish on {0} in the tab that opened. This window signs in by itself when you’re done; if no tab opened, choose Open Plaza.',action:'Check status',link:'Open Plaza'},
  pending:{step:'Step 2 of 3 · Waiting for approval',title:'Waiting for the Plaza owner',text:'You’ll get an email when the owner decides. You can close this window; the Terminal keeps checking.',action:'Check status',link:'View request on Plaza'},
  scheduled:{step:'Step 3 of 3 · Sign in',title:'Access approved',text:'Sign-in opens at {0}.',action:'Check status'},
  approved:{title:'Sign in',text:'',action:'Sign in'},
};
// A Terminal someone has already used and signed out of: signing in again is just Sign in, not a setup step.
const SIGN_IN_AGAIN={title:'Sign in',text:'',action:'Sign in'};
// The Plaza this window is connected to, not an address typed and not yet connected.
function plazaHost(){
  const node=document.querySelector('[data-plaza-address]');
  try{return new URL(node?.dataset.connectedUrl||node?.textContent||'').host;}catch{return 'Plaza';}
}
// The address typed while it isn't the connected one (null otherwise), and the line under its box. The panel draws itself
// again as its parts load (connected:settings), so both are kept here and drawn with it (connected.js settingsHTML).
let typedAddress=null,addressNote='',connecting=false,signInHeld=false;
const addressForm=()=>document.querySelector('[data-plaza-address-form]');
function sayAddress(key){
  addressNote=key;const form=addressForm();if(!form)return;
  const status=form.querySelector('[data-plaza-address-status]');if(key)setUIText(status,key);else status.replaceChildren();
  form.querySelector('[type=submit]').disabled=connecting;
}
// For the panel being drawn. Settings opened again, or a window signed in, starts from the connected address.
export function plazaAddress(connected,signedIn){
  if(signedIn||!addressForm()&&!connecting){typedAddress=null;addressNote='';}
  return {url:typedAddress??connected,note:addressNote,connecting};
}
// Sign in waits while an address is typed and not connected: it would sign in to the Plaza still connected. Asked again
// whenever the page changes (initialize), as a panel drawn again and a check that ended bring the buttons back.
const SIGN_IN='[data-window-signin],[data-connect-plaza],[data-password-submit],[data-connected-form=signin] button';
function holdSignIn(){
  const waits=typedAddress!==null&&!!addressForm();
  if(waits)for(const button of document.querySelectorAll(SIGN_IN)){if(!button.disabled){button.disabled=true;button.dataset.waitsForAddress='';}}
  else if(signInHeld)for(const button of document.querySelectorAll('[data-waits-for-address]')){button.disabled=false;delete button.dataset.waitsForAddress;}
  signInHeld=waits;
}
let shown=null;  // the access step on screen, redrawn in a language chosen later
let refusedHere=null;  // Plaza's reason for refusing this window's latest sign-in (password-signin.js)
// A window whose account was deleted on Plaza (account_deletion.DELETED_REASON) says so in its title, and points to
// another account rather than to the Plaza owner (Alvin, 2026-12-16, "Say it was deleted").
const DELETED_REASON='This account was deleted on Plaza, so this Terminal removed its data here.';
function render(state,panel,status,button){
  shown=state;
  // A signed-in window that loaded before its account's approval came back: it catches up now (connected.js), and
  // its panel drops Request access instead of relabelling it Sign in.
  if(!panel.matches('[data-plaza-access]')&&['approved','signed-in'].includes(state.status)&&!state.blocked&&!state.offline){
    document.dispatchEvent(new CustomEvent('plaza-access:approved'));return;}
  // The Plaza owner blocked this Terminal or account: no request can be made until it is unblocked.
  const stage=state.blocked?{step:'Request access',title:state.blocked,text:'Ask the Plaza owner if you need access.',action:'Check status'}
    :state.status==='approved'&&state.usedBefore?SIGN_IN_AGAIN
    :STAGES[state.status]||{title:'Checking Plaza access…',text:'',action:'Check status'};
  // Sign in reuses this Terminal's approved login, so it names that account (on the sign-in panel's button); another
  // account uses Use another account.
  const account=state.status==='approved'?state.signInAccount??state.ownerEmail:null;
  const signInAs=panel.matches('[data-plaza-access]')&&!state.blocked?account:null;
  // Sign in never uses an account it can't name: an approved login Plaza gave no name for signs in with the form.
  const unnamed=state.status==='approved'&&!account;
  // Plaza refused this window's latest sign-in, or signed the window out, for a reason of its own (an account the
  // Plaza owner blocked): that reason leads the panel in place of this Terminal's own access step.
  const refused=panel.matches('[data-plaza-access]')&&!state.blocked&&(refusedHere?{title:'Plaza refused this sign-in',reason:refusedHere}
    :state.refused===DELETED_REASON?{title:'This account was deleted',reason:state.refused,next:'Sign in with another account.'}
    :state.refused?{title:'Plaza signed this window out',reason:state.refused}:null);
  panel.classList.toggle('is-refused',!!refused);
  // This window was signed in until the Terminal signed it out (its sign-in ended, or another tab signed it out): it
  // says so while Sign in can bring it back, instead of looking like a window that was never signed in.
  const ended=panel.matches('[data-plaza-access]')&&!refused&&!state.blocked&&state.status==='approved'?signedOutNote():null;
  const step=panel.querySelector('[data-access-step]'),title=panel.querySelector('[data-access-title]');
  if(step)step.textContent=refused||ended?'':stage.step?t(stage.step):'';
  if(title)title.textContent=refused?t(refused.title):ended?t('This window was signed out'):t(stage.title,plazaHost());
  const parts=[];
  if(refused)parts.push(t(refused.reason),t(refused.next||'Use another account, or ask the Plaza owner.'));
  else if(ended)parts.push(t(ended.elsewhere?'It was signed out in another tab.':'Its Plaza sign-in ended.'),
    t('Sign in again; its data browsers and strategies come back.'));
  else{
    // A signed-in window's panel has no title line: the reason it is blocked leads its status.
    if(!title&&state.blocked)parts.push(t(state.blocked));
    if(state.status==='pending'&&state.ownerEmail)parts.push(t('Requested as {0}.',state.ownerEmail));
    if(stage.text)parts.push(t(stage.text,state.status==='scheduled'&&state.validFrom?new Date(state.validFrom*1000).toLocaleString():plazaHost()));
    if(state.status==='approved'&&!signInAs&&stage!==SIGN_IN_AGAIN)parts.push(account?t('Sign in as {0} to start.',account):t('Sign in to start.'));
  }
  // A signed-out window signs in here, with the account and password typed into the Terminal (password-signin.js).
  const actions=panel.querySelector('[data-access-actions]');
  const typed=!!actions&&panel.matches('[data-plaza-access]')&&!state.blocked&&!state.offline&&(REQUEST.includes(state.status)||unnamed);
  if(typed&&REQUEST.includes(state.status)&&state.status!=='not-requested'&&!refused)parts.push(t('Sign in to request access again.'));
  // The access request's mail went to its approver: only a request still waiting says it is delayed.
  if(state.status==='pending'&&state.notifications?.some(x=>x.status==='retrying'))parts.push(t('Email delayed; Plaza will retry.'));
  if(state.checking)parts.push(t('Checking with Plaza…'));
  status.textContent=parts.filter(Boolean).join(' ');
  button.textContent=signInAs?t('Sign in as {0}',signInAs):t(stage.action,plazaHost());button.dataset.stage=state.status;
  button.classList.toggle('primary',stage.action!=='Check status');
  actions?.querySelectorAll('[data-access-link],[data-access-alternate]').forEach(node=>node.remove());
  let form=panel.querySelector('[data-password-signin]');
  if(actions&&panel.matches('[data-plaza-access]')&&(typed||state.status==='approved')){
    // The form starts with the account this window last used, unless that is the account Sign in already uses.
    const last=state.ownerEmail&&state.ownerEmail!==state.signInAccount?state.ownerEmail:'';
    if(!form){form=passwordForm({account:typed?state.ownerEmail||'':last});actions.before(form);}
    form.dataset.lastAccount=last;
    form.hidden=!typed&&!form.dataset.opened;
  }else if(form)form.hidden=true;
  // Once Use another account opened the form, the form is the only way to sign in here.
  const opened=!typed&&!!form&&!form.hidden;
  button.hidden=typed||opened;
  if(stage.link&&state.authorizationUrl){
    const link=document.createElement('a');link.dataset.accessLink='';link.className=state.status==='draft'?'button primary':'button';
    link.href=withLanguage(state.authorizationUrl);link.target='_blank';link.rel='noopener';link.textContent=t(stage.link);
    if(!actions)status.append(' ',link);else if(state.status==='draft')button.before(link);else button.after(link);
  }
  // Other accounts sign in only once this Terminal is approved.
  if(actions&&state.status==='approved'&&!opened&&!typed){
    const other=document.createElement('button');other.type='button';other.className='button';other.textContent=t('Use another account');
    Object.assign(other.dataset,{passwordToggle:'',accessAlternate:''});button.after(other);
  }
  // When Plaza can't be reached, warn above the last known step and offer another Plaza.
  panel.querySelector('[data-access-warning]')?.remove();
  if(state.offline&&panel.matches('[data-plaza-access]')){
    const warning=document.createElement('div');warning.dataset.accessWarning='';warning.className='plaza-access-warning';warning.setAttribute('role','alert');
    const heading=document.createElement('strong');heading.textContent=t('Can’t reach {0}',plazaHost());
    const text=document.createElement('p');text.textContent=t('This is the last step this Terminal saw. Try again, or connect this Terminal to another Plaza.');
    const retry=document.createElement('button');retry.type='button';retry.className='button';retry.dataset.accessRetry='';retry.textContent=t('Try again');
    warning.append(heading,text,retry);
    if(document.querySelector('input[data-plaza-address]:not(:disabled)')){
      const other=document.createElement('button');other.type='button';other.className='button';other.dataset.accessOtherPlaza='';other.textContent=t('Connect to another Plaza');warning.append(other);
    }
    panel.prepend(warning);
  }
}
async function check(action){
  const button=document.querySelector('[data-connect-plaza]');
  if(!button)return;
  // A panel drawn again while a check runs is checked once that one ends, so it never stays without its state.
  if(busy){setTimeout(()=>check(action),300);return;}
  const panel=button.closest('[data-plaza-access]')||button.parentElement;
  const status=panel.querySelector('[data-connect-status]');
  busy=true;button.disabled=true;
  try{
    // Show the saved step at once; the live answer from Plaza replaces it. The
    // panel's first render reuses the start-up check; later checks ask afresh.
    const first=!action&&!button.dataset.stage;
    if(first&&!fresh()){
      try{render({...await api('/api/auth/connect/saved',undefined,'GET'),checking:true},panel,status,button);}catch{}
    }
    let state=action==='request'?await api('/api/auth/connect',{}):await liveStatus(!first);
    if(action==='request'){
      const tab=plazaTab;plazaTab=null;
      if(state.status==='draft'&&state.authorizationUrl&&tab&&!tab.closed)tab.location.href=withLanguage(state.authorizationUrl);
      else tab?.close();
    }
    if(['rejected','cancelled','revoked','expired'].includes(state.status))want(false);
    if(wanted()&&OPEN.includes(state.status))waited=true;
    else if(wanted()&&!waited&&state.status==='approved')want(false);
    // Approval signs in the window that chose Sign in to … and waited for it; any other window chooses Sign in.
    // Sign in reuses the Terminal's approved login in any browser window.
    if((action==='signin'||wanted()&&waited)&&state.status==='approved'&&!state.offline){
      if(!state.enabled)state=await api('/api/auth/connect',{});
      // A window already signed in to another account approved this Terminal for that account: it keeps its own login.
      if(state.enabled&&state.status==='approved'){state=await api('/api/auth/connect/poll',{});if(state.status==='signed-in'){want(false);if(!state.account)await api('/api/auth/window-signin/approved',{});await activateWindowSession();return;}}
    }
    render(state,panel,status,button);
    if(state.offline)timer=setTimeout(()=>check(),30000);
    // While someone finishes on Plaza, look every few seconds so this window signs in soon after.
    else if(state.enabled&&['draft','pending','scheduled'].includes(state.status))timer=setTimeout(()=>check(),state.status==='draft'&&wanted()?3000:15000);
  }catch(error){
    plazaTab?.close();plazaTab=null;
    // The check failed: its heading stops saying it is checking, and the reason reads in the window's language.
    // The next check, in 30 s, or a redraw, replaces both.
    const title=panel.querySelector('[data-access-title]');if(title)setUIText(title,'Can’t check Plaza access');
    status.textContent=requestFailure(error.message);addNextStep(status,error.message);
    // Its access step stays unknown, so its buttons stay hidden: Try again asks at once (it also asks again in 30 seconds).
    const retry=document.createElement('button');retry.type='button';retry.className='button';retry.dataset.accessRetry='';retry.textContent=t('Try again');
    status.append(' ',retry);timer=setTimeout(()=>check(),30000);
  }
  finally{busy=false;button.disabled=false;}
}
document.addEventListener('click',event=>{
  // Sign out (connected.js) ends this tab's wish to sign in: nothing signs the window in again by itself.
  if(event.target.closest('[data-connected-action=signout]')){want(false);return;}
  if(event.target.closest('[data-access-retry]')){clearTimeout(timer);check();return;}
  // Use another account opens the sign-in form in this window, starting with the account this window last used.
  const toggle=event.target.closest('[data-password-toggle]');
  if(toggle){const form=toggle.closest('[data-plaza-access]')?.querySelector('[data-password-signin]');
    if(form){form.dataset.opened='1';form.hidden=false;form.elements.identifier.value=form.dataset.lastAccount||'';
      (form.dataset.lastAccount?form.elements.password:form.elements.identifier).focus();
      form.closest('[data-plaza-access]').querySelector('[data-connect-plaza]').hidden=true;toggle.remove();}return;}
  if(event.target.closest('[data-access-other-plaza]')){const input=document.querySelector('input[data-plaza-address]');input?.scrollIntoView({block:'center'});input?.focus();input?.select();return;}
  // Open Plaza on a request still waiting to be finished asks for it again first. Plaza keeps the same request and
  // takes this window's return address, so a request an older Terminal started (whose return named no window and
  // landed on the default Plaza) can still be finished here.
  const access=event.target.closest('[data-access-link]');
  if(access){
    const connect=access.closest('[data-plaza-access]')?.querySelector('[data-connect-plaza]');
    if(connect?.dataset.stage==='draft'&&!shown?.blocked&&!busy){
      event.preventDefault();clearTimeout(timer);plazaTab=openPlazaTab();want(true);check('request');}
    return;
  }
  const button=event.target.closest('[data-connect-plaza]');if(!button)return;
  clearTimeout(timer);
  // A button whose status isn't known yet only checks it: it never requests access or signs in.
  const stage=button.dataset.stage,blocked=!!shown?.blocked;
  if(REQUEST.includes(stage)&&!blocked&&!busy){plazaTab=openPlazaTab();want(true);}
  check(REQUEST.includes(stage)&&!blocked?'request':stage==='approved'?'signin':undefined);
});
document.addEventListener('change',async event=>{
  if(!event.target.matches('[data-network-local]'))return;
  const status=event.target.closest('.connected-settings')?.querySelector('[data-network-status]');
  try{await api('/api/network',{preferLocal:event.target.checked},'PUT');if(status)status.textContent='Connection preference saved.';}
  catch(error){if(status)status.textContent=error.message;}
});
async function initialize(){
  holdSignIn();
  const connect=document.querySelector('[data-connect-plaza]:not([data-loaded])');
  if(connect){connect.dataset.loaded='true';clearTimeout(timer);check();}
  const checkbox=document.querySelector('[data-network-local]:not([data-loaded])');if(!checkbox)return;
  checkbox.dataset.loaded='true';
  try{const state=await api('/api/network',undefined,'GET');checkbox.checked=state.preferLocal;const text=state.routes.map(route=>route.route==='lan'?'Local network':route.route==='local'?'This computer':'Internet');const status=document.querySelector('[data-network-status]');if(status)status.innerHTML=label('Direct HTTPS')+' · '+[...new Set(text)].map(name=>label(name)).join(', ');}
  catch{}
}
const observer=new MutationObserver(initialize);
observer.observe(document.documentElement,{subtree:true,childList:true});
initialize();

async function renderTrustedPlazas(){
  const container=document.querySelector('[data-trusted-plazas-list]:not([data-loaded])');
  if(!container)return;
  container.dataset.loaded='true';
  const status=document.querySelector('[data-trusted-plazas-status]');
  try{
    const data=await api('/api/trusted-plazas',undefined,'GET');
    container.replaceChildren();
    for(const plaza of data.plazas){
      const row=document.createElement('div');row.className='setting-row';
      const statusLabel={'not-requested':'Not requested',draft:'Request not submitted',pending:'Awaiting approval',approved:'Approved',rejected:'Rejected',cancelled:'Cancelled',revoked:'Revoked',expired:'Expired',scheduled:'Scheduled',active:'Approved'}[plaza.status]||plaza.status;
      const name=document.createElement('span');name.textContent=plaza.origin+' · '+t(statusLabel)+(plaza.current?' · '+t('Active'):'');
      // Another trusted Plaza connects this window with that Plaza's own approval, as typing its address would.
      const address=document.querySelector('[data-plaza-address-form] [data-plaza-address]');
      const connect=!plaza.current&&address?document.createElement('button'):null;
      if(connect){connect.type='button';connect.textContent=t('Connect');connect.dataset.trustedPlazaConnect=plaza.origin;connect.disabled=address.disabled;
        if(address.disabled)connect.title=t('Sign out of this window before changing its Plaza address.');
        connect.onclick=async()=>{connect.disabled=true;setUIText(status,'Checking Plaza…');try{await connectPlaza(plaza.origin);}catch(e){setUIText(status,e.message);connect.disabled=false;}};}
      const remove=document.createElement('button');remove.type='button';remove.textContent=t('Remove Plaza');
      name.title=(plaza.validFrom?new Date(plaza.validFrom*1000).toLocaleString():t('Immediately'))+' → '+(plaza.validUntil?new Date(plaza.validUntil*1000).toLocaleString():t('No expiry'));
      remove.title=t('Revoke agent trust and disconnect from this Plaza');
      remove.onclick=async()=>{remove.disabled=true;try{await api('/api/trusted-plazas/'+encodeURIComponent(plaza.id),undefined,'DELETE');row.remove();status.textContent=t('Plaza removed. Connection credentials are disabled.');if(plaza.current)location.reload();}catch(e){status.textContent=e.message;remove.disabled=false;}};
      row.append(...[name,connect,remove].filter(Boolean));container.append(row);
    }
    if(!data.plazas.length)status.textContent=t('No trusted Plazas.');
  }catch(e){status.textContent=requestFailure(e.message);}
}
new MutationObserver(renderTrustedPlazas).observe(document.documentElement,{childList:true,subtree:true});
renderTrustedPlazas();
// A newly connected installation asks for its language after this panel appears; redraw what t() wrote.
function redraw(){
  const button=document.querySelector('[data-connect-plaza]');
  if(button&&shown&&!busy){const panel=button.closest('[data-plaza-access]')||button.parentElement;render(shown,panel,panel.querySelector('[data-connect-status]'),button);}
}
document.addEventListener('ui-language:changed',()=>{
  const list=document.querySelector('[data-trusted-plazas-list]');if(list){delete list.dataset.loaded;renderTrustedPlazas();}
  redraw();
});
// The sign-in form reports Plaza's refusal here, so it leads the panel instead of sitting under the form's button.
document.addEventListener('plaza-access:refused',event=>{refusedHere=event.detail?.reason||null;redraw();});

// Changing one window's destination never copies its Plaza session or settings.
async function connectPlaza(url){await api('/api/plaza-connection',{url},'PUT');history.replaceState({},'','#plaza');location.reload();}
document.addEventListener('submit',async event=>{
 const form=event.target.closest('[data-plaza-address-form]');if(!form)return;
 event.preventDefault();event.stopImmediatePropagation();
 if(connecting)return;connecting=true;sayAddress('Checking Plaza…');
 try{await connectPlaza(form.elements.url.value);}
 catch(error){connecting=false;sayAddress(error.message);}
},true);
document.addEventListener('input',event=>{
 const form=event.target.closest('[data-plaza-address-form]');if(!form)return;
 const input=form.elements.url,plain=url=>url.trim().replace(/\/$/,'');
 typedAddress=plain(input.value)===plain(input.dataset.connectedUrl)?null:input.value;
 holdSignIn();
 if(!connecting)sayAddress(typedAddress===null?'':'Connect to this Plaza before signing in.');
});
