import {uiBundle} from './phema-i18n.js';
import {ui as uiHTML,label,message,attribute,translate,resolvedLocale,currentLocale} from './i18n.js';
import {panelHTML,esc,browserState,agentTabsDeclaration,agentTabsOf,agentTabBrowser} from './connected.js';
import {layoutStyle,templateStyle,layoutScope} from './layout-presentation.js';
import {hiddenPanels,splittersHTML} from './layout-splitters.js';
// A tab of a Browser's own tabbed view may show in a Retis Window of its own (app.js popOutTab), while the Terminal page
// can show one (`tabWindows`). b.poppedTabs: those tabs (tab id → window key), each with a note in its place here;
// b.soloTab: in that window, the one tab it shows, without the strip.
let tabWindows=()=>false;
const POPOUT='<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-8 8M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>';
export function renderBrowserPanels(b,design=b.design,path=''){
 const layout=design.layout,view=layout.tabbedView;
 // A Phema's split containers apply to its own page, not to Phemas nested in it.
 const hidden=path?new Set():hiddenPanels(b),borders=path?'':splittersHTML(b);
 if(!view){
  const declared=!path&&agentTabsDeclaration(b);
  return layout.children.map(p=>declared&&p.id===declared.panel?agentTabsHTML(b,p,layout,hidden):renderPanel(p,b,layout,path,hidden)).join('')+borders;
 }
 const solo=!path&&b.soloTab&&view.tabs.find(t=>t.id===b.soloTab);
 if(solo){const scope=layoutScope(layout,solo.id);return uiHTML`<section data-panel-id="${esc(view.id)}" class="layout-tabs solo-tab"><nav hidden></nav><div data-tab-content class="layout-tab-content" style="${esc(layoutStyle(scope))}">${scope.children.map(p=>renderPanel(p,b,scope,path)).join('')}</div></section>`;}
 const tabKey=b.id+(path?'::'+path:''),active=view.tabs.find(t=>t.id===b.layoutTabs?.[path||'root'])||view.tabs[0],root=layoutScope(layout),scope=layoutScope(layout,active.id),prefix='layout-tab-'+tabKey;
 const popped=!path&&b.poppedTabs||{},offer=!path&&tabWindows(b);
 return borders+root.children.filter(n=>n.id!==view.id).map(p=>renderPanel(p,b,root,path,hidden)).join('')+uiHTML`<section data-panel-id="${esc(view.id)}" class="layout-tabs" style="${esc(templateStyle(view,root))}"><nav role="tablist" ${attribute('aria-label','{0} views',message(design.title))}>${view.tabs.map(t=>uiHTML`<button type="button" role="tab" id="${esc(prefix+'-'+t.id)}" data-layout-tab="${esc(t.id)}" data-tab-browser="${esc(tabKey)}" aria-selected="${t.id===active.id}" tabindex="${t.id===active.id?0:-1}" aria-controls="${esc(prefix+'-content')}"${popped[t.id]?' data-tab-popped '+attribute('title','In its own window'):''}>${label(t.title)}</button>${offer&&t.id===active.id&&!popped[t.id]?uiHTML`<button type="button" class="icon-button layout-tab-popout" data-action="pop-out-tab" data-id="${esc(b.id)}" data-tab="${esc(t.id)}" ${attribute('aria-label','Open {0} in its own window',message(t.title))} title="Open in its own window">${POPOUT}</button>`:''}`).join('')}</nav><div data-tab-content role="tabpanel" id="${esc(prefix+'-content')}" aria-labelledby="${esc(prefix+'-'+active.id)}" class="layout-tab-content" style="${esc(layoutStyle(scope))}">${popped[active.id]?uiHTML`<div data-panel-id="own-window" class="own-window-note"><p>Shown in its own Retis Window.</p><div class="own-window-actions"><button type="button" class="button" data-action="show-tab-window" data-id="${esc(b.id)}" data-tab="${esc(active.id)}">Show window</button><button type="button" class="button" data-action="dock-tab" data-id="${esc(b.id)}" data-tab="${esc(active.id)}">Back into this window</button></div></div>`:scope.children.length?scope.children.map(p=>renderPanel(p,b,scope,path)).join(''):uiHTML`<p data-panel-id="empty" class="panel-note">No templates configured for this tab. Add them in App Consultant.</p>`}</div></section>`;
}
function renderPanel(p,b,layout=b.design.layout,path='',hidden=new Set()) {
  const style=templateStyle(p,layout)+(hidden.has(p.id)?';display:none':'');
  if(p.template==='phema'){
    const childPath=[path,p.componentId].filter(Boolean).join('/'),child=browserState(b).nestedLayouts?.[childPath];
    return uiHTML`<section data-panel-id="${esc(p.id)}" class="template-panel nested-phema" style="${esc(style)}"><div class="panel-heading"><h3>${label(p.title)}</h3><span class="muted">Phema</span></div><div class="nested-phema-layout" data-phema-ui="${esc(JSON.stringify(uiBundle(child)||{}))}" style="${esc(child?layoutStyle(child.design.layout):'')}">${child?renderBrowserPanels(b,child.design,childPath):uiHTML`<p class="panel-note">Loading</p>`}</div></section>`;
  }
  return panelHTML({...p,type:p.type==='phemar'?'discussion':p.template},b,style);
}

// The panel a Phema names for agent tabs (phemacast:agent-tabs), with a tab for each view the agent the page names
// offers now (connected.js agentTabsOf): the panel itself first, under its own title. Each other tab shows its own
// Browser's panel. With no such view the panel shows as it is, without a strip. The chosen tab is kept with the
// Browser's layout tabs, under `agent-tabs`.
const AGENT_TABS='agent-tabs';
const token=id=>String(id).replace(/[^A-Za-z0-9_-]/g,'-').slice(0,80);
function agentTabsHTML(b,p,layout,hidden){
 // Always this section, with or without tabs: the panel stays the same element when tabs come or go, so its view
 // keeps running (panel-refresh.js refreshes the strip and the content in place). Without tabs the strip is hidden,
 // or shows only that the tabs are loading.
 const listed=agentTabsOf(b),tabs=listed?.tabs||[];
 const locale=b.uiLanguage||currentLocale(),first=token(p.id),chosen=b.layoutTabs?.[AGENT_TABS];
 const active=tabs.find(tab=>token(tab.id)===chosen&&token(tab.id)!==first),current=active?token(active.id):first;
 const tabKey=b.id+'::'+AGENT_TABS,prefix='agent-tab-'+token(b.id);
 const buttons=!tabs.length?[]:[{id:first,title:label(p.title)},...tabs.map(tab=>({id:token(tab.id),title:esc(tab.titles?.[locale]||tab.title)}))];
 let scope={...layout,tabbedView:undefined,children:[{...p,position:{column:1,row:1,columnSpan:layout.columns||12,rowSpan:1}}]},content;
 if(!active)content=renderPanel(scope.children[0],b,scope,'');
 else{
  const tab=agentTabBrowser(b,active.id);
  if(tab?.design){scope=tab.design.layout;content=scope.children.map(node=>renderPanel(node,tab,scope,'')).join('');}
  else if(tab?.failed)content=uiHTML`<div data-panel-id="agent-tab-failed" class="panel-note" role="alert"><p>${esc(tab.failed)}</p><button type="button" data-agent-tab-retry="${esc(tab.id)}">${label('Try again')}</button></div>`;
  else content=waitingHTML(tab?.since||Date.now());
 }
 const loading=listed.loading?waitingHTML(listed.since,'agent-tabs-loading'):'';
 return uiHTML`<section data-panel-id="${esc(p.id)}" class="layout-tabs agent-tabs" style="${esc(templateStyle(p,layout)+(hidden.has(p.id)?';display:none':''))}"><nav role="tablist" ${attribute('aria-label','{0} views',message(p.title))}${!tabs.length&&!loading?' hidden':''}>${buttons.map(t=>uiHTML`<button type="button" role="tab" id="${esc(prefix+'-'+t.id)}" data-layout-tab="${esc(t.id)}" data-tab-browser="${esc(tabKey)}" aria-selected="${t.id===current}" tabindex="${t.id===current?0:-1}" aria-controls="${esc(prefix+'-content')}">${t.title}</button>`).join('')}${loading}</nav><div data-tab-content role="tabpanel" id="${esc(prefix+'-content')}" aria-labelledby="${esc(prefix+'-'+current)}" class="layout-tab-content" style="${esc(layoutStyle(scope))}">${content}</div></section>`;
}
// A tab opening, or the tabs being read again, shows that it is loading and the seconds it has waited (AGENTS.md).
let ticking=0;
function tickWaiting(){
 const lines=typeof document==='undefined'?[]:[...document.querySelectorAll('[data-agent-tab-since]')];
 if(!lines.length){clearInterval(ticking);ticking=0;return;}
 for(const line of lines){
  const seconds=line.querySelector('[data-ui-key="{0} s"]'),n=Math.max(0,Math.floor((Date.now()-Number(line.dataset.agentTabSince))/1000));
  if(seconds){seconds.dataset.uiArgs=JSON.stringify([n]);seconds.textContent=translate(resolvedLocale(seconds),'{0} s',n);}
 }
}
function waitingHTML(since,id='agent-tab-waiting'){
 // Ticks often enough that a line started between two ticks still counts whole seconds on time.
 if(!ticking&&typeof setInterval==='function')ticking=setInterval(tickWaiting,250);
 return uiHTML`<p data-panel-id="${esc(id)}" class="panel-note agent-tab-waiting" role="status" data-agent-tab-since="${esc(String(since))}">${label('Loading')} ${label('{0} s',Math.max(0,Math.floor((Date.now()-since)/1000)))}</p>`;
}

export function installLayoutTabs(onChange,findBrowser,offerWindows){
if(offerWindows)tabWindows=offerWindows;
document.addEventListener('click',event=>{const button=event.target.closest('[data-layout-tab]');if(!button)return;const [id,path]=button.dataset.tabBrowser.split('::'),browser=findBrowser?.(id);if(!browser)return;browser.layoutTabs={...browser.layoutTabs,[path||'root']:button.dataset.layoutTab};onChange();});
document.addEventListener('keydown',event=>{const button=event.target.closest('[data-layout-tab]');if(!button||!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const buttons=[...button.parentElement.querySelectorAll('[data-layout-tab]')],index=buttons.indexOf(button),next=buttons[event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length];next.click();document.getElementById(next.id)?.focus();});

}
