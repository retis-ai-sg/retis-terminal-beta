import {terminalHeaders} from './terminal-session.js';
import {label,setUIText} from './i18n.js';
// The Plaza's privacy policy, terms and support pages (Plaza's legal_links, read by account_deletion.py), under the
// account in Settings → Plaza account and under the sign-in form. Nothing shows when the Plaza names none.
const NAMES=[['privacy','Privacy policy'],['terms','Terms of use'],['support','Support']];
const USABLE=/^(?:https:\/\/|http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?(?:\/|$))/;
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let links=null,loading=null;
export function loadLegalLinks(){
  if(!loading)loading=fetch('/api/account/legal-links',{credentials:'same-origin',headers:terminalHeaders(),cache:'no-store'})
    .then(response=>response.ok?response.json():{links:{}}).catch(()=>({links:{}}))
    .then(value=>(links=value&&typeof value.links==='object'&&value.links||{}));
  return loading;
}
function entries(value){return NAMES.filter(([key])=>USABLE.test(String(value?.[key]||''))).map(([key,name])=>[value[key],name]);}
// For HTML the panel builds as text: the links once read; the first call reads them and redraws the panel.
export function legalLinksHTML(){
  if(!links){loadLegalLinks().then(()=>document.dispatchEvent(new CustomEvent('connected:settings')));return '';}
  const found=entries(links);
  return found.length?`<p class="legal-links" data-legal-links>${found.map(([url,name])=>`<a href="${esc(url)}" target="_blank" rel="noopener">${label(name)}</a>`).join(' · ')}</p>`:'';
}
// For a node the page made itself, such as the sign-in form.
export async function showLegalLinks(node){
  const found=entries(await loadLegalLinks());
  node.replaceChildren();
  found.forEach(([url,name],index)=>{if(index)node.append(' · ');const link=document.createElement('a');link.href=url;link.target='_blank';link.rel='noopener';setUIText(link,name);node.append(link);});
  node.hidden=!found.length;
}
