import {refreshPhemaFrame} from './phema-frame-refresh.js';
import {displayDateTime} from './time-display.js';
import {reloadBrowserPhema,setCompositionViewParameters} from './connected.js';
import {installPhemaEdit,mountPhemaEdit,phemaEditToolbar,togglePhemaEdit,phemaEditGesture} from './browser-phema-edit.js';
import {uiBundle,resolveUIMessage,validateUIBundle} from './phema-i18n.js';
import {currentComponentPage,carriedValues} from './component-page.js';
import {managerPage} from './manager-entry.js';

import {normalizeResearchState} from './workspace-storage.js';
import {normalizeContentOverrides} from './content-policies.js';
import {openBrowserLanguageDialog,openLanguageChoice} from './browser-language.js';
import {closeOnOutsideClick} from './dialog-dismiss.js';
import {redrawKeepingFocus} from './redraw-keeping-focus.js';
import {ui as uiHTML,label,attribute,message,t,applyUI,validLocale,setUIAttribute,setLocale,scopedTranslate,currentLocale,savedLocale} from './i18n.js';
import {keepAboveDialogs,writeAboveDialogs} from './above-dialogs.js';
// The toast shows over any open dialog: while it shows, it is drawn inside the topmost one (above-dialogs.js).
const toastNode=document.getElementById('toast'),toastAbove=keepAboveDialogs(toastNode,{shown:()=>toastNode.classList.contains('visible')});
// A workspace keeps the default name as saved and shows it in the window's language.
const DEFAULT_WORKSPACE='Research desk';
const workspaceName=w=>w?.name===DEFAULT_WORKSPACE?t(DEFAULT_WORKSPACE):(w?.name||'');
import {refreshSavedLayouts} from './layout-updates.js';
import {watchPhemaChanges,saveReloadDraft,takeReloadDraft} from './phema-reload.js';
import {normalizeFieldBindings} from './field-bindings.js';
import {normalizeRefreshOverrides,refreshPolicy,refreshLabel,refreshFields} from './block-refresh.js';
import {renderBrowserPanels,installLayoutTabs} from './layout-tabs.js';
import {browserLayoutStyle,installSplitters} from './layout-splitters.js';
import {normalizeSplits} from './layout-split.js';
import {layoutFetchStatus,countedStatus,statusHTML as fetchStatusHTML,updateStatus} from './layout-status.js';
import {refreshPanels} from './panel-refresh.js';
import {keepMounted} from './composition-renderers.js';
import {captureOperationDrafts,restoreOperationDrafts} from './operation-form-drafts.js';
const operationDraftScopes=new WeakMap();
import {normalizeInstrumentOverrides,browserSymbol} from './browser-instruments.js';
import {providerOrigin,consultantURL} from './host-context.js';
import {runtime, accountName, connect, api, scopedStorage, statusHTML, settingsHTML, syncBrowsers, setBrowserLanguage, browserState, browserCompany, panelHTML, loadCatalog, discussionHTML, remoteIdOf, releaseBrowser, followBrowser, setBrowserParameters} from './connected.js';
import {installAICommands,newPageName,askToSpend,askToAllow,askToConfirm,undoToast,viewUndo,titleIn,viewPanel} from './ai-commands.js';
import {startPageSocket,pageSocket,socketURL} from './page-socket.js';
import {browserKey} from './browser-key.js';
import {terminalPresence,browserPlatform} from './terminal-presence.js';
import {requestFailure} from './failure-messages.js';
import {mountedAgentViews,reloadAgentViews} from './agent-view-renderer-adapter.js';
import {createUnsavedWork,guardLeaving} from './unsaved-work.js';
import {confirmClose,confirmRemove,confirmEditing} from './unsaved-prompt.js';
import {createRecentlyClosed} from './recently-closed.js';
import {captureForAI} from './ai-capture.js';
// The notification centre, views' first-open intros, and a window's Save and copy picture (gaps 10-12, 2026-12-08).
import {noticeBellHTML,installNotices,recordNotice,unreadBadgeHTML} from './notices.js';
// What the notice of an AI app's action says: the action, the page and the changed fields.
import {aiNotice,fieldsNotice,pageName,changeLine,changedFields,changedSettings,changedSource,controlItem,controlLabel,controlValue,fieldLabel,secretName} from './ai-notices.js';
import {introButtonHTML,installViewIntros} from './view-intro.js';
import {saveButtonHTML,installWindowSave,saveWindow} from './window-save.js';
import {installLinkGroups,joinGroup,nextGroup,linkChipHTML,thisWindow,reload as reloadLinks,GROUPS as LINK_GROUPS} from './link-groups.js';
import {runningPhemas} from './scheduled-runs.js';
import * as sideRail from './side-rail.js';
await connect();
import {installWorkspaceLauncher,openingIndicator} from './agent-workspaces.js';
import {resolveWorkspaceEntry,workspaceEntryReference} from './workspace-entry-navigation.js';
import {installPhemaSelector,readStarterWorkspace,readWorkspaceTemplates,openWorkspaceTemplate,templateIn,workspaceTemplate} from './phema-selector.js';
import {createViewLinks,createPageOpener,createPlaceOpener,createPlaceCaller} from './open-link.js';
import {setViewPageOpener,setViewPlaceOpener,setViewPlaceCaller} from './agent-view-renderer.js';
import {openFeedbackDialog} from './feedback-dialog.js';
import {agentStorages} from './phema-storages.js';
import {LayoutPreviews} from './layout-previews.js';
import {installUniversalSearch} from './universal-search.js';
const workspaceLauncher=installWorkspaceLauncher({request:api,text:t,showButton:false});
const layoutPreviews=new LayoutPreviews(api);
// A Phema's owner you don't trust yet can be trusted on Plaza's own page, from its signed owner record.
const trustOwner=record=>{
 if(!runtime.plaza.url||!record||record.account===runtime.user?.id)return null;
 const raw=new TextEncoder().encode(JSON.stringify(record)),b64=btoa(String.fromCharCode(...raw)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
 return new URL(runtime.plaza.url).origin+'/trusted-agents/accounts?owner='+b64;
};
// New Data Browser searches this Terminal's Phemas and every agent library this account may use, found through Plaza.
// Which storages it searches and whether opening arranges the windows are this window's preference.
const chooserPreference={get:()=>runtime.settings?.preferences?.phemaChooser||null,async set(value){
 if(runtime.settings?.preferences)runtime.settings.preferences.phemaChooser=value;
 await api('/api/settings',{method:'PUT',body:{phemaChooser:value}});
}};
// Where the viewer last put each Phema's window (moved, resized, maximized), kept like the chooser's choices: a
// preference of this account and Terminal window in the Terminal's store. A new window of that Phema opens there.
// The sources chosen for each Phema, kept as its window places are, so they come back when it opens again (#895, D8).
const phemaSources=createPhemaSources({read:()=>runtime.settings?.preferences?.phemaSources,async write(list){
 if(runtime.settings?.preferences)runtime.settings.preferences.phemaSources=list;
 if(runtime.user)await api('/api/settings',{method:'PUT',body:{phemaSources:list}});
}});
// What each open Browser's choices were when last looked at, so only a change is kept: a window no one touched, still
// on 自動, never drops what another window of the same Phema chose.
const seenSources=new WeakMap();
function rememberSources(){
 for(const b of ui.browsers||[]){
  const key=phemaWindowKey(b);if(!key)continue;
  const parts=sourceParts(b.contentOverrides),value=JSON.stringify(parts),before=seenSources.get(b);
  seenSources.set(b,value);
  if(before===value||(before===undefined&&value==='{}'))continue;
  phemaSources.remember(key,parts);
 }
}
const phemaWindows=createPhemaWindows({read:()=>runtime.settings?.preferences?.phemaWindows,async write(list){
 if(runtime.settings?.preferences)runtime.settings.preferences.phemaWindows=list;
 if(runtime.user)await api('/api/settings',{method:'PUT',body:{phemaWindows:list}});
}});
const phemaSelector=installPhemaSelector({request:api,toEntry:phemaToEntry,workspaceId:()=>currentWorkspace().id,text:t,onOpen:args=>openChosenPhema(args),previews:layoutPreviews,trustOwner,
 // Room for one more page: twelve at most, checked before the owner is asked (a Retis Window replaces its own page).
 room:()=>RETIS||ui.browsers.length<12,
 // A workspace on this canvas showing one page maximized, where Arrange windows tiles the others out of sight (#760).
 singlePage:()=>!RETIS&&!SEPARATE()&&ui.focus===true&&ui.browsers.length>0,
 storages:()=>agentStorages({request:api,toEntry:phemaToEntry,workspaceId:()=>currentWorkspace().id,text:t}),preference:chooserPreference,
 // The libraries' lists as last shown, for this Terminal tab only; each opening asks the libraries again and replaces them.
 cache:{read:()=>chooserLists().getItem('phema-chooser-lists'),write:value=>chooserLists().setItem('phema-chooser-lists',value)}});
// In Separate windows the chooser opens in a new Retis Window each time, and a window's own session store is a copy
// taken when it opened: lists kept there would reach no later window. A Retis Window keeps them in the session store of
// the Terminal tab that opened it, so the next window's chooser opens on them; without that tab, in its own.
function chooserLists(){
 if(retisKey)try{const opener=window.opener;if(opener&&!opener.closed&&opener.location.origin===location.origin)return scopedStorage(opener.sessionStorage);}catch{}
 return scopedStorage();
}
import {WorkspaceClient,loadSavedWorkspaces,terminalBusy} from './workspace-client.js';
import {WorkspacePreviews} from './workspace-previews.js';



import {hydratePhemaPayload,phemaToEntry} from './phema-transfer.js';
import {terminalURL,terminalWindow,handOverNextRequest,windowHandedOver,onWindowHandedOver} from './terminal-session.js';
import {retisKey,retisHeld,createBus,openRetisWindows,retisURL,retisName,closedWindows} from './window-bus.js';
import {onWindowSignIn} from './window-signin.js';
let workspaceClient=new WorkspaceClient(api,scopedStorage());
import { initializeTheme, applyAccountTheme, renderThemeSettings } from './theme.js';
import { sessionName, sessionNameTagHTML, applySessionName, sessionNameSettingsHTML, windowActionsHTML } from './session-name.js';

import { renderPlazaStatus, closePlazaStatus } from './plaza-status.js';
import { normalizeFrame, moveFrame, resizeFrame, tileFrames, cascadeFrame, openingFrame } from './window-geometry.js';
import { phemaWindowKey, restoredFrame, createPhemaWindows, hasCanvasPlace } from './phema-windows.js';
import { createPhemaSources, sourceParts, withKeptSources } from './phema-sources.js';
import { readWorkspaceStore, STORAGE_KEY, normalizeMessages, normalizeDiscussionDrafts, normalizeInteractionDrafts, normalizeDocument } from './workspace-storage.js';
import { normalizeLayoutEntry, bindLayoutEntry, layoutKind } from './layout-library.js';

import { layoutStyle, templateStyle, layoutScope, usesFreePlacement, renderDesignMap } from './layout-presentation.js';
import { toComposableEntry } from './layout-composition.js';
import { PLAZA_PULSES } from './plaza-pulses.js';
import { openWorkspaceHistory, historyPictures, offerRestoreUndo, dropRestoreUndo } from './workspace-history.js';

initializeTheme();

const $ = (s) => document.querySelector(s);
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (v, digits = 2) => Number(v).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const signed = (v) => `${v >= 0 ? '+' : ''}${fmt(v)}%`;
const paths = {
  bell: uiHTML`<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>`,
  sidebar: uiHTML`<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m6-11-3 3 3 3"/>`,
  grid: uiHTML`<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>`,
  agents: uiHTML`<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="m8.2 10.9 7.6-3.8M8.2 13.1l7.6 3.8"/>`,
  sparkle: uiHTML`<path d="m12 3 2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4L12 3Z"/><path d="m20 2 .7 2.3L23 5l-2.3.7L20 8l-.7-2.3L17 5l2.3-.7L20 2Z"/>`,
  plus: uiHTML`<path d="M12 5v14M5 12h14"/>`, close: uiHTML`<path d="m6 6 12 12M6 18 18 6"/>`,
  edit: uiHTML`<path d="m16 3 5 5-12 12-6 1 1-6L16 3Zm-3 3 5 5"/>`,
  chart: uiHTML`<path d="M4 3v17h17M7 14l4-5 4 3 6-7"/>`,
  settings: uiHTML`<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="16" cy="17" r="3"/>`,
  arrow: uiHTML`<path d="M5 12h14m-5-5 5 5-5 5"/>`, down: uiHTML`<path d="m7 10 5 5 5-5"/>`,
  globe: uiHTML`<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>`,
  book: uiHTML`<path d="M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3V4Zm9 2v15"/>`,
  copy: uiHTML`<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M15 8V4H4v11h4"/>`,
  expand: uiHTML`<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/>`,
  command: uiHTML`<path d="M9 9V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V9Z"/>`,
  check: uiHTML`<path d="m5 12 4 4L19 6"/>`, clock: uiHTML`<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>`,
  file: uiHTML`<path d="M14 3H5v18h14V8l-5-5Z M14 3v6h5M8 13h8M8 17h5"/>`,
  chat: uiHTML`<path d="M21 11a9 9 0 0 1-9 9H4l-2 2V11a9 9 0 0 1 19 0Z"/><path d="M7 10h9M7 14h6"/>`,
  key: uiHTML`<circle cx="8" cy="9" r="5"/><path d="m12 13 8 8m-4-4 3-3m-6 0 3-3"/>`,
  layers: uiHTML`<path d="m12 3 10 5-10 5L2 8l10-5Zm-10 9 10 5 10-5M2 16l10 5 10-5"/>`,
  wallet: uiHTML`<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M3 8V4l14-2v3m4 7h-6v5h6"/>`,
  calendar: uiHTML`<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 2v6M17 2v6M3 11h18M8 15h3"/>`,
  search: uiHTML`<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>`,
  refresh: uiHTML`<path d="M20 7v5h-5M4 17v-5h5M6 7a7 7 0 0 1 12-2l2 2M4 17l2 2a7 7 0 0 0 12-2"/>`,
  save: uiHTML`<path d="M19 21H5a2 2 0 0 1-2-2V3h14l4 4v12a2 2 0 0 1-2 2ZM7 3v6h9V3M7 21v-8h10v8"/>`,
  popout: uiHTML`<path d="M14 4h6v6M20 4l-8 8M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>`,
  popin: uiHTML`<path d="M20 4l-7 7M13 6v5h5M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>`,
};
function icon(name, cls = '') { return uiHTML`<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.grid}</svg>`; }
const layoutIcon = { market:'globe', research:'search', comparison:'layers', portfolio:'wallet', event:'calendar' };
const ui = { modal: null, settingsTab: 'workspace', recommendation: null, prompt: '', target: 'new', focus: false, activeId: null, browsers: [], connections: [], density: 'comfortable', sidebarCollapsed: matchMedia('(max-width:720px)').matches, arrange: false, terminalCommandOpen:false, terminalDraft:'' };
// A Retis Window (phema-window.html) shows one Browser of this Terminal window in a browser window of its own. The
// Terminal page keeps the workspace and is the only page that saves it; the two talk over the window bus (window-bus.js).
const RETIS=!!retisKey;
const bus=createBus();
// A Browser this Terminal page shows in a Retis Window: the canvas keeps its place with a placeholder, and the Retis
// Window owns its Browser instance.
// The layout this Terminal window uses (Settings → 終端視窗): One window, or Separate windows, where a small Retis
// Terminal toolbar replaces the top bar and sidebar and every Phema shows in a Retis Window of its own (Alvin,
// 2026-12-01). A phone keeps one window. The toolbar may itself be a small window of its own (?toolbar=small).
// A phone: a touch screen whose shorter side is a phone's. (A popup in a headless browser reports its own size as the
// screen's, so the size alone isn't enough.)
const PHONE=(globalThis.navigator?.maxTouchPoints||0)>0&&Math.min(globalThis.screen?.width||1024,globalThis.screen?.height||1024)<=720;
const pageParams=new URLSearchParams(location.search);
const TOOLBAR_SMALL=!RETIS&&pageParams.get('toolbar')==='small';
// A Retis Window opened by New Data Browser to choose its Phema (decision 7: the chooser opens in a new window).
const CHOOSE=RETIS&&pageParams.get('choose')==='1';
// Terminal settings in a window of their own, opened from the toolbar (Alvin, 2026-12-02: "open settings become a
// dialog on a window, make it an independent window"): a Retis Window page with no Phema, showing only Settings.
const PANEL=RETIS&&pageParams.get('panel')==='settings';
const layoutMode=()=>runtime.settings?.preferences?.layoutMode==='separate'?'separate':'single';
const SEPARATE=()=>!RETIS&&!PHONE&&layoutMode()==='separate';
const ownWindow=b=>!RETIS&&!!b&&(SEPARATE()||b.placement?.open===true);
const notOwn=list=>list.filter(b=>!ownWindow(b));
// A Phema moving between this page and a Retis Window keeps its instance: the page that showed it hands the instance
// over, by the Phema's Browser key, instead of stopping it while the other page starts a new one. With several windows
// opening at once that stopping and starting held the Terminal up for half a minute (Alvin, 2026-12-01: "all separate
// windows loading very long time"). handoff: instances this page let go, until their window takes them.
const handoff=new Map();
function syncHere(list){
  for(const b of list)if(ownWindow(b)){const remote=releaseBrowser(b.id);if(remote)handoff.set(b.previewId,remote);}
  syncBrowsers(notOwn(list).filter(b=>!b.soloTab),ui.workspaceId,renderData);
  // A tab in a window of its own follows the instance the Terminal page has for its Browser (popOutTab).
  for(const b of list)if(b.soloTab)followBrowser(b,b.follows||null,forwardTabValues);
}
// Its page values go to the Terminal page, the only page that writes its Browser's, which answers once they are saved.
function forwardTabValues(values){
  const id=crypto.randomUUID();
  return bus.request('tab-values',{id,key:retisKey,values},'tab-values-taken',{match:m=>m.id===id,timeoutMs:30000}).then(answer=>{
    if(!answer)throw new Error(t('Its Terminal window did not take the change. Try again.'));
    // A value the page refused: its keys, with the values that page has now.
    if(!answer.ok)throw Object.assign(new Error(String(answer.error||'')),answer.refused?{refused:answer.refused,values:answer.values}:{});
    return answer.values;
  });
}
// A Phema coming back from its window takes over the instance its window showed (that window lets go of it).
function takeBack(b){
  const remote=retisRemote.get(b.previewId)||handoff.get(b.previewId);
  if(remote)b.adoptRemote=remote;
  handoff.delete(b.previewId);
  bus.send('close',{key:b.previewId,keep:!!remote});
}
// The Terminal page's view of its Retis Windows: the processes their Browsers report, the windows this page opened,
// since when a window's lock has been free, which windows are open now, the one in front, and the new windows still
// choosing their Phema.
const retisRemote=new Map(),retisHandles=new Map(),missingSince=new Map(),retisStarted=Date.now(),choosing=new Map();
let retisOpen=new Set(),frontKey=null,settingsOrigin=null;
// Tabs in Retis Windows of their own (popOutTab): the instance each window last said it follows, and the Browser of
// each tab put back lately, so a change its window sent just before still lands.
const tabRemote=new Map(),dockedTabs=new Map();
// Separate windows (P3, P4): the windows seen open since this page started, those this page closed itself, the
// screens the browser lets the page list, and windows placed away from a screen that is missing, with where this page
// put them.
const seenOpen=new Set(),closingByUs=new Set(),awayFrom=new Map(),expectPlace=new Map();
// Windows opened at their Phema's kept place, by key: the outer place they must have. window.open sizes a window's page,
// not its frame, so the first place it reports is set right once, and it never grows by its title bar on each reopen.
const fitOnce=new Map();
// Windows at a place the Terminal chose, not the person, by key: that place, or 'first' for the place a window that
// was choosing its Phema first says it is at. It is kept as the window's place in this workspace, but never as its
// Phema's (rememberOwnPlace) until the person moves or resizes it. New windows still choosing their Phema, by key:
// where they opened. A New window that chose a Phema with a last size takes that size when it first says where it is.
const untouched=new Map(),chooserAt=new Map(),sizeOnReport=new Map();
let screenList=null,screenDetails=null;
// Recently closed (最近關閉): every Phema closed in this window, newest 10 for 7 days, kept by the Terminal for the account
// and window so a reload keeps it (recently-closed.js; Alvin 2026-12-14).
const recentClosed=createRecentlyClosed({request:(path,options={})=>api(path,options),signedIn:()=>!!runtime.user&&!RETIS});
// Installed as an app with its title bar hidden (window-controls-overlay, manifest.json): the page's own bar, the
// Retis Window's Phema bar or the toolbar, takes the title bar's place.
const overlay=globalThis.navigator?.windowControlsOverlay;
// The Retis Terminal app shows the Terminal in windows of its own (plan B, P7): its retisHost lists the screens, says
// where this window is, places it, brings it to the front, keeps the toolbar above other windows, and lets the page's
// own bar move the window. Pop-ups are never blocked there, and the screens need no permission.
const HOST=(()=>{try{const h=globalThis.retisHost;return h&&typeof h.place==='function'&&typeof h.on==='function'?h:null;}catch{return null;}})();
// Unsaved work in this page and, on the Terminal page, in its Retis Windows (unsaved-work.js); set up once the bus and
// the workspace are ready. workspaceSave: the workspace save on its way, if any.
let unsavedWork=null,workspaceSave=null,saveInWindow=null;
// The Windows app (retisHost kind 'windows', packaging/desktop/windows/RetisWindows.cs) draws no caption on a Retis Window or
// on the toolbar: the page's bar is the caption there (CSS app-region), with the window's own buttons at its right.
const WINDOWS_HOST=HOST?.kind==='windows';
const hostFrameless=()=>WINDOWS_HOST&&(RETIS&&!PANEL||document.documentElement.hasAttribute('data-host-toolbar'));
const markTitlebar=()=>{document.documentElement.dataset.titlebar=HOST?(WINDOWS_HOST?(hostFrameless()?'host-windows':''):'host'):overlay?.visible?'overlay':'';};
if(overlay){markTitlebar();overlay.addEventListener('geometrychange',markTitlebar);}
if(HOST){
  markTitlebar();
  // The page's bar moves the window: the app is told where the bar is, and where the controls on it are.
  let sent='',timer=0;
  const rects=selector=>[...document.querySelectorAll(selector)].map(node=>node.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0)
    .map(r=>[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]);
  const regions=()=>{
    timer=0;const bar=':is(.retis-body .browser-chrome,.retis-toolbar,.phema-selector.fills-window>header)',drag=rects(bar);
    const controls=drag.length?[...document.querySelectorAll(`${bar} :is(button,a,select,input,textarea,label,form,[role=button],[contenteditable])`)]:[];
    const noDrag=controls.map(node=>node.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0).map(r=>[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]);
    // Which control each is (its action), for the app's own checks.
    const names=controls.filter(node=>{const r=node.getBoundingClientRect();return r.width>0&&r.height>0;}).map(node=>node.dataset.action||'');
    // The Phema's name is a button people grab the window by: pressed and moved, it drags the window in the app.
    const soft=drag.length?rects('.retis-body .browser-chrome .browser-title'):[];
    const text=JSON.stringify([drag,noDrag,soft]);if(text===sent)return;sent=text;HOST.regions({drag,noDrag,soft,names});
  };
  const later=()=>{if(!timer)timer=setTimeout(()=>{regions();if(WINDOWS_HOST)hostCaption();},120);};
  new MutationObserver(later).observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['class','style','hidden','open']});
  addEventListener('resize',later);
}
// The Windows app's window buttons (minimize, maximize or restore, close) at the right of the bar that is the window's
// caption, as Windows draws them: the Mac's three are the system's own. The toolbar strip has no maximize. They sit
// outside #app, so drawing the page again never takes them away.
let captionNode=null;
function hostCaption(){
  const bar=hostFrameless()?document.querySelector(':is(.retis-body .browser-chrome,.retis-toolbar)'):null;
  if(!bar){captionNode?.remove();captionNode=null;document.documentElement.style.removeProperty('--host-caption-width');return;}
  const strip=document.documentElement.hasAttribute('data-host-toolbar');
  if(!captionNode||captionNode.dataset.strip!==String(strip)){
    captionNode?.remove();
    captionNode=document.createElement('div');captionNode.className='host-caption';captionNode.dataset.strip=String(strip);
    const button=(action,glyph,name)=>{const b=document.createElement('button');b.type='button';b.dataset.caption=action;b.textContent=glyph;b.title=label(name);b.setAttribute('aria-label',label(name));return b;};
    captionNode.append(button('minimize','\uE921','Minimize'));
    if(!strip)captionNode.append(button('zoom',HOST.maximized?'\uE923':'\uE922',HOST.maximized?'Restore':'Maximize'));
    captionNode.append(button('close','\uE8BB','Close'));
    captionNode.addEventListener('click',event=>{const action=event.target.closest('[data-caption]')?.dataset.caption;if(action)HOST[action]();});
    document.body.append(captionNode);
  }
  const box=bar.getBoundingClientRect();
  captionNode.style.top=Math.round(box.top)+'px';captionNode.style.height=Math.round(Math.min(box.height,strip?60:40))+'px';
  document.documentElement.style.setProperty('--host-caption-width',captionNode.childElementCount*46+'px');
}
if(WINDOWS_HOST){
  HOST.on(event=>{
    if(typeof event?.maximized!=='boolean'||!captionNode)return;
    const zoom=captionNode.querySelector('[data-caption=zoom]');
    if(zoom){zoom.textContent=event.maximized?'\uE923':'\uE922';zoom.title=label(event.maximized?'Restore':'Maximize');zoom.setAttribute('aria-label',zoom.title);}
  });
  // The Phema's name on the bar is a button, and where people grab a window: a press that moves drags the window, a
  // press that doesn't is the button's click (as the Mac app's soft regions do).
  let press=null;
  document.addEventListener('pointerdown',event=>{
    const title=hostFrameless()&&event.button===0?event.target.closest?.('.retis-body .browser-chrome .browser-title'):null;
    press=title?{x:event.clientX,y:event.clientY,title}:null;
  },true);
  document.addEventListener('pointermove',event=>{
    if(!press||Math.hypot(event.clientX-press.x,event.clientY-press.y)<4)return;
    const title=press.title;press=null;
    title.addEventListener('click',stop=>{stop.preventDefault();stop.stopImmediatePropagation();},{capture:true,once:true});
    HOST.drag();
  },true);
  document.addEventListener('pointerup',()=>{press=null;},true);
}
// Installed as an app (Chrome's Install, Safari's Add to Dock), the Terminal page's own window is the toolbar in
// Separate windows: a strip at the top of its screen, as the small toolbar window is in a browser (Alvin, 2026-12-01:
// "it is a floating window, not toolbar"). STRIP: this page's window becomes the strip.
const APP_WINDOW=!RETIS&&!HOST&&!TOOLBAR_SMALL&&(()=>{try{return matchMedia('(display-mode: standalone),(display-mode: window-controls-overlay),(display-mode: minimal-ui)').matches;}catch{return false;}})();
const STRIP=TOOLBAR_SMALL||APP_WINDOW;
// The screen-wide place of this page's window: the app's, else the browser's.
const outerFrame=()=>HOST?.frame||{x:screenX,y:screenY,width:outerWidth,height:outerHeight};
// The app keeps the toolbar above other windows in Separate windows, and makes it the Terminal window again after.
let hostToolbar=null;
function syncHostToolbar(){
  // A toolbar strip shows the strip only; in the app the rest of its window is see-through (Alvin, 2026-12-01: "make
  // it a real toolbar and not show the window again").
  const strip=!RETIS&&(STRIP||HOST)&&SEPARATE();
  document.documentElement.toggleAttribute('data-toolbar-strip',strip);
  document.documentElement.toggleAttribute('data-host-toolbar',strip&&!!HOST);
  if(WINDOWS_HOST){markTitlebar();hostCaption();hostShape();}
  syncStripFloor();
  if(!HOST||RETIS)return;const on=SEPARATE();if(on===hostToolbar)return;hostToolbar=on;HOST.toolbar(on?'on':'off');
}
// The toolbar is one row, never two: its buttons keep their words while the row has room for them, and show only
// their icons when it hasn't (Alvin, 2026-12-03: "never display in second row, if space not enough, keep icon only").
// Still without room, the Terminal's name beside its logo goes too.
// It also measures the row with every word shown (toolbarWords), which the small toolbar takes as its width
// (stripWidth), and watches the row: when what it holds changes (the language, the window's name, the points, a count,
// a button that comes or goes), it measures again and the small toolbar takes the new width (Alvin, 2026-12-27, #553
// item 10: "Size to its words").
let toolbarWords=0,watchedRow=null;
const rowWatch=typeof MutationObserver==='function'?new MutationObserver(()=>{fitToolbarWords();sizeStripToWords();}):null;
function fitToolbarWords(){
  const bar=document.querySelector('.retis-toolbar');if(!bar)return;
  bar.removeAttribute('data-icons-only');bar.removeAttribute('data-name-hidden');
  if(rowWatch&&bar!==watchedRow){
    rowWatch.disconnect();watchedRow=bar;
    rowWatch.observe(bar,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['hidden']});
  }
  // The row as wide as its items with their words, with the 16 px `tight` keeps before the buttons on the right.
  const width=bar.style.width;bar.style.width='max-content';
  toolbarWords=Math.ceil(bar.getBoundingClientRect().width)+16;
  bar.style.width=width;
  const tight=()=>{
    const actions=bar.querySelector(':scope>.top-actions'),before=actions?.previousElementSibling;
    const room=actions&&before?actions.getBoundingClientRect().left-before.getBoundingClientRect().right:Infinity;
    return bar.scrollWidth>bar.clientWidth+1||room<16;
  };
  if(!tight())return;
  bar.setAttribute('data-icons-only','');
  if(tight())bar.setAttribute('data-name-hidden','');
}
// Chrome keeps a window at least about 100 pt tall, so an installed app's toolbar window can't be a 60 pt strip
// (Alvin, 2026-12-03: "the toolbar still have a large blank area below"). While no menu has grown it, a toolbar window
// that stays between 84 px and STRIP_ROOM is that tall strip: one row of taller buttons, each word under its icon,
// fills it (windows.css data-strip-tall), and a menu that grows the window opens below the same row.
// Up to STRIP_ROOM the toolbar's one row of taller buttons is its whole window; only a window taller than this says
// it is the toolbar.
const STRIP_ROOM=160;
let stripFloor=0,stripGrown=0;
function syncStripFloor(){
  if(!STRIP||HOST)return;
  if(!SEPARATE())stripFloor=0;
  else if(!stripGrown)stripFloor=innerHeight>=84&&innerHeight<=STRIP_ROOM?innerHeight:0;
  document.documentElement.toggleAttribute('data-strip-tall',!!stripFloor);
  if(stripFloor)document.documentElement.style.setProperty('--strip-floor',stripFloor+'px');
  else document.documentElement.style.removeProperty('--strip-floor');
}
addEventListener('resize',()=>{syncStripFloor();fitToolbarWords();});
document.fonts?.ready.then(()=>{fitToolbarWords();sizeStripToWords();}).catch(()=>{});
const narrowViewport=matchMedia('(max-width:720px)');
let narrowSidebarOpen=false;
const sidebarIsCollapsed=()=>narrowViewport.matches?!narrowSidebarOpen:ui.sidebarCollapsed;
narrowViewport.addEventListener('change',()=>{narrowSidebarOpen=false;if(document.querySelector('.app-body'))render();});
Object.assign(ui, { workspaces:[], workspaceId:null, storageError:null });
Object.assign(ui, { proposals:[], proposal:null });


const previews=new WorkspacePreviews({api,user:()=>RETIS?null:runtime.user,workspace:()=>currentWorkspace(),browsers:()=>ui.browsers,state:browserState,saved:persistPreviewWorkspace,changed:record=>{if(record)layoutPreviews.remember(record);}});

let lastFocus = null;
let nextId = 1;
let chartId = 0;
let topZ = 1;
let gesture = null;
let ignoreDragClick = false;
let sessionTransition=false;

function createBrowser(command,customLayout=null){
 command=String(command??'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,499);
 const original=customLayout;customLayout=customLayout?normalizeLayoutEntry(customLayout):null;
 const rec=customLayout?bindLayoutEntry(customLayout,command):{layoutId:'content',ticker:'',tickers:[],dbl:{id:'empty-container',title:'Data Browser',params:{},dataRequirements:[],layout:{id:'empty-grid',type:'grid',columns:12,children:[]}}};
 return {id:'browser-'+nextId++,previewId:crypto.randomUUID(),uiLanguage:null,command,layoutId:rec.layoutId,ticker:rec.ticker,tickers:rec.tickers,design:rec.dbl,customLayout,range:'1M',showRequirements:false,paused:false,selectedReport:null,messages:[],frame:null,z:++topZ,commandOpen:false,commandDraft:command,...(original&&!customLayout?{unsupportedLayout:original}:{})};
}
function openWorkspacePhema(entry){
  let browser=ui.browsers.find(b=>b.customLayout?.id===entry.id),maximized=true;
  if(!browser){
    // Its name, in the viewer's language when the Phema carries one, says which Phema waits: an agent's operation may open
    // it on its own (phemacast:open-result). The key goes with it, so a place that shows it can redraw it.
    if(ui.browsers.length>=12){const name=resolveUIMessage([uiBundle(entry)],currentLocale(),String(entry.name||entry.design?.title||''),(_locale,key)=>t(key));
     throw Object.assign(new Error(t('Close a browser before opening {0}.',name)),{uiKey:'Close a browser before opening {0}.',uiArgs:[name]});}
    browser=createBrowser('CONTENT',entry);browser.sourceMode='parameters';
    // An entry opens maximized, unless the viewer last left its window somewhere else.
    const saved=placeRemembered(browser);if(saved){maximized=saved.maximized;ui.arrange=false;}
    ui.browsers.push(browser);if(SEPARATE())browser.openWindow=true;
  }
  ui.activeId=browser.id;ui.focus=maximized;
  return browser;
}
// A save the Terminal couldn't take is tried again until it is saved; a reload then finds what
// was open.
const SAVE_RETRY_MS=5000;
let saveRetry=0;
function retrySave(error){
 if(saveRetry||!runtime.user||!terminalBusy(error))return;
 saveRetry=setTimeout(()=>{saveRetry=0;if(ui.storageError&&runtime.user)persist();},SAVE_RETRY_MS);
}
// Set when a signed-in window loaded no saved workspace: it then opens the starter workspace (openStarterWorkspace).
let starterPending=false;
async function restore({strict=false}={}) {
  let saved;starterPending=false;
  try {
    const reloadDraft=takeReloadDraft(scopedStorage());
    if(runtime.user){saved=await loadSavedWorkspaces(workspaceClient);ui.storageError=null;}
    else {const result=readWorkspaceStore(scopedStorage());saved=reloadDraft||result.data;ui.storageError=result.error;}
  } catch(error) { ui.storageError = error.message;dropRestoreUndo(scopedStorage());if(strict)throw error;const local=readWorkspaceStore(scopedStorage());saved=local.data; }
  if(RETIS){await restoreRetis(saved);return;}
  // Loaded after a restore from Workspace history: 復原 puts back the version it replaced (#1187).
  if(runtime.user&&saved&&!ui.storageError)offerRestoreUndo({api,storage:scopedStorage(),undoToast,label,html:uiHTML,notice:toast});
  if (saved) {
    ui.density = saved.settings.density;
    if (typeof saved.settings.sidebarCollapsed === 'boolean') ui.sidebarCollapsed = saved.settings.sidebarCollapsed;
    ui.workspaces = saved.workspaces.map(workspaceFromSaved);
    selectWorkspace(ui.workspaces.find(w=>w.id===saved.activeWorkspaceId) || ui.workspaces[0]);
  } else {
    // No saved workspace: start empty. Signed in, with the account's workspace server answering, the window then
    // opens what its Plaza's App Consultant publishes as the starter workspace.
    const workspace = { id:crypto.randomUUID(), name:DEFAULT_WORKSPACE, updatedAt:Date.now(), browsers:[], activeId:null, focus:false, arrange:true, terminalDraft:'' };
    ui.workspaces = [workspace];
    selectWorkspace(workspace);
    starterPending=!!runtime.user&&!ui.storageError;
  }
  // The Phemas closed in this window before, for the account now signed in.
  recentClosed.load().then(()=>{if(!sessionTransition)render();},()=>{});
}
// A Retis Window shows its one Browser as the Terminal page has it now, or as last saved when that page doesn't answer.
async function restoreRetis(saved){
 if(PANEL){
  const w=workspaceFromSaved({id:crypto.randomUUID(),name:'',updatedAt:Date.now(),browsers:[],activeIndex:0,focus:false});
  ui.workspaces=[w];selectWorkspace(w);return;
 }
 const answer=await bus.request('want',{key:retisKey},'browser',{match:m=>m.key===retisKey&&!!m.snapshot,timeoutMs:1500});
 let snapshot=answer?.snapshot,workspaceId=answer?.workspaceId||(CHOOSE?pageParams.get('workspace'):null);
 if(!snapshot)for(const w of saved?.workspaces||[]){const found=w.browsers.find(b=>b.previewId===retisKey||Object.values(b.poppedTabs||{}).includes(retisKey));if(found){snapshot=found;workspaceId=w.id;break;}}
 snapshot=normalizedBrowser(snapshot);
 const w=workspaceFromSaved({id:typeof workspaceId==='string'?workspaceId:crypto.randomUUID(),name:'',updatedAt:Date.now(),
  browsers:snapshot?[snapshot]:[],activeIndex:0,focus:!!snapshot});
 ui.workspaces=[w];selectWorkspace(w);ui.focus=!!snapshot;
 // One tab of a Browser on the Terminal page (popOutTab): this window shows that tab and follows that page's instance,
 // which that page names once it has one when it didn't answer now (tab-instance).
 const shown=w.browsers[0],tab=typeof answer?.tab==='string'?answer.tab:Object.entries(shown?.poppedTabs||{}).find(([,key])=>key===retisKey)?.[0];
 if(shown)delete shown.poppedTabs;
 if(shown&&tab){shown.soloTab=tab;shown.follows=typeof answer?.remoteId==='string'?answer.remoteId:null;}
 else if(shown&&typeof answer?.remoteId==='string')shown.adoptRemote=answer.remoteId;
}
// A Browser another page sent over the window bus, checked as a saved workspace's Browser is.
function normalizedBrowser(snapshot){
 if(!snapshot||typeof snapshot!=='object')return null;
 try{return normalizeDocument({version:2,activeWorkspaceId:'retis',workspaces:[{id:'retis',name:'Retis',browsers:[snapshot]}],settings:{}}).workspaces[0].browsers[0]||null;}
 catch{return null;}
}
// A saved workspace as this page keeps it: on restore, and for a copy of another Terminal window's (open_workspace).
// Each Browser window gets a new id here (createBrowser).
function workspaceFromSaved(w){
 const browsers = w.browsers.map(b => ({ ...createBrowser(b.command,b.customLayout), ...(b.placement?{placement:b.placement}:{}), ...(b.poppedTabs?{poppedTabs:{...b.poppedTabs}}:{}), linkGroup:b.linkGroup||null,opened:b.opened||{},layoutSplits:normalizeSplits(b.layoutSplits), terminalDocumentId:b.terminalDocumentId,previewId:b.previewId||crypto.randomUUID(),range:b.range,sourceMode:b.sourceMode||'parameters',contentSnapshotId:b.contentSnapshotId,selectionKey:typeof b.selectionKey==='string'?b.selectionKey:null,uiLanguage:validLocale(b.uiLanguage)?b.uiLanguage:null, frame:b.frame, z:b.z, messages:b.messages||[], discussionDrafts:b.discussionDrafts||{},interactionDrafts:normalizeInteractionDrafts(b.interactionDrafts),fieldBindings:normalizeFieldBindings(b.fieldBindings),contentOverrides:normalizeContentOverrides(b.contentOverrides),refreshOverrides:normalizeRefreshOverrides(b.refreshOverrides),instrumentOverrides:normalizeInstrumentOverrides(b.instrumentOverrides),parameterValues:normalizeResearchState(b.parameterValues),researchView:normalizeResearchState(b.researchView),commandDraft:b.commandDraft??b.command,commandOpen:b.commandOpen===true,layoutTabs:b.layoutTabs, layoutPublication:b.layoutPublication,consultantId:b.consultantId || null,unsupportedLayout:b.unsupportedLayout || null }));
 topZ = Math.max(topZ, ...browsers.map(b => b.z));
 const workspace={ id:w.id, name:w.name, updatedAt:w.updatedAt, browsers, activeId:browsers[w.activeIndex]?.id || null, focus:w.focus, arrange:browsers.length>0 && browsers.every(b=>!b.frame), terminalDraft:'' };
 workspace.lastSnapshot=workspaceContent(workspace);
 return workspace;
}
// The starter workspace: the Phemas the App Consultant's Getting started document names, each opened through the
// App Consultant's own selection like Open in New Data Browser. The Terminal chooses none of them itself. It runs
// once, and only while the empty workspace is untouched; without a published starter the window stays empty.
async function openStarterWorkspace(){
  if(!starterPending)return;
  starterPending=false;
  const workspace=currentWorkspace(),untouched=()=>currentWorkspace()===workspace&&!workspace.browsers.length;
  try{
    // The status line names each step it waits for: Plaza's list, the App Consultant's entry, each starter Phema.
    let owner='App Consultant';
    const plaza=(()=>{try{return new URL(runtime.plaza.url).host;}catch{return 'Plaza';}})();
    const starter=await workspaceLauncher.openPreferred({name:'App Consultant',where:plaza,
      resolve:(entry,say)=>{owner=entry.name||owner;say?.('Asking {0} for the starter workspace…',owner);
        return resolveWorkspaceEntry({entry,request:api,toEntry:phemaToEntry,workspaceId:workspace.id,text:t});},
      present:(detail,say)=>readStarterWorkspace({phema:detail.phema,request:api,toEntry:phemaToEntry,workspaceId:workspace.id,
        locale:document.documentElement.lang||'en',limit:12,
        onProgress:({name,index,total})=>say?.('Reading {0} from {1} ({2} of {3})…',name||owner,owner,String(index),String(total))})});
    if(!starter||!untouched())return;
    if(!starter.phemas.length)throw new Error(t('None of its Phemas is available to this account.'));
    if(starter.name&&workspace.name===DEFAULT_WORKSPACE){workspace.name=starter.name;render();}
    // It lays out the new, empty workspace it fills: each Phema opens straight into its own tile of an even
    // arrangement for all of them (or where the viewer last left it), so no window moves once it is shown.
    const tiles=tileFrames(starter.phemas.length,canvasBounds());
    for(const [index,phema] of starter.phemas.entries()){
      if(currentWorkspace()!==workspace)break;  // the viewer moved to another workspace meanwhile
      await openSelectedPhema({phema,sourceMode:'parameters',target:'new',frame:tiles[index]});
    }
    // The list's first Phema is the one in front, maximized only if the viewer last left it so.
    const first=workspace.browsers[0];
    if(first&&currentWorkspace()===workspace){ui.activeId=first.id;first.z=++topZ;ui.focus=keptPlace(first)?.maximized===true;render();await persist();}
  }catch(error){
    console.warn('Starter workspace:',error.message);
    toast(t('The starter workspace could not open: {0}',error.message));
    // The toast's notice is already read: the empty workspace also says why, with Try again.
    if(untouched()){ui.starterFailure=requestFailure(error.message);render();}
  }
}
const currentWorkspace = () => ui.workspaces.find(w=>w.id===ui.workspaceId);
function workspaceSnapshot(w) {
  return { id:w.id, name:w.name, updatedAt:w.updatedAt, browsers:w.browsers.map(b=>({command:b.command,...(b.placement?{placement:b.placement}:{}),...(b.poppedTabs?{poppedTabs:{...b.poppedTabs}}:{}),linkGroup:b.linkGroup||null,opened:b.opened||{},layoutSplits:normalizeSplits(b.layoutSplits),terminalDocumentId:b.terminalDocumentId,previewId:b.previewId,range:b.range,sourceMode:b.sourceMode||'parameters',contentSnapshotId:b.contentSnapshotId,selectionKey:b.selectionKey||null,uiLanguage:validLocale(b.uiLanguage)?b.uiLanguage:null,frame:b.frame,z:b.z,messages:b.messages||[],discussionDrafts:b.discussionDrafts||{},interactionDrafts:normalizeInteractionDrafts(b.interactionDrafts),fieldBindings:normalizeFieldBindings(b.fieldBindings),contentOverrides:normalizeContentOverrides(b.contentOverrides),refreshOverrides:normalizeRefreshOverrides(b.refreshOverrides),instrumentOverrides:normalizeInstrumentOverrides(b.instrumentOverrides),parameterValues:normalizeResearchState(b.parameterValues),researchView:normalizeResearchState(b.researchView),commandDraft:b.commandDraft??b.command,commandOpen:b.commandOpen===true,layoutTabs:b.layoutTabs,...(b.customLayout?{customLayout:b.customLayout}:{}),...(b.layoutPublication?{layoutPublication:b.layoutPublication}:{}),...(b.consultantId?{consultantId:b.consultantId}:{}),...(b.unsupportedLayout?{unsupportedLayout:b.unsupportedLayout}:{})})), activeIndex:w.browsers.findIndex(b=>b.id===w.activeId), focus:w.focus };
}
function workspaceContent(w) {
  const {updatedAt,...snapshot}=workspaceSnapshot(w);
  return JSON.stringify(snapshot);
}
function captureWorkspace() {
  const w = currentWorkspace();
  if (!w) return;
  Object.assign(w, { browsers:ui.browsers, activeId:ui.activeId, focus:ui.focus, arrange:ui.arrange, terminalDraft:ui.terminalDraft });
  const serialized = workspaceContent(w);
  if (serialized !== w.lastSnapshot) { w.updatedAt=Date.now(); w.lastSnapshot=serialized; }
}
function selectWorkspace(w) {
  ui.starterFailure=null;
  // The Retis Windows of the workspace being left close; their Browsers are back in its canvas when it opens again.
  if(!RETIS)for(const b of ui.browsers||[])if(ownWindow(b)&&!w.browsers.includes(b)){closingByUs.add(b.previewId);bus.send('close',{key:b.previewId});}
  ui.workspaceId=w.id;
  ui.browsers=w.browsers;
  ui.activeId=w.activeId;
  ui.focus=w.focus && !!w.activeId;
  ui.arrange=w.arrange;
  ui.terminalDraft=w.terminalDraft;
  ui.terminalCommandOpen=false;
}
// After a save goes quiet, a small picture of the window area is filed with that version of the workspace.
const historyPicture=historyPictures({api,area:()=>document.querySelector('.window-canvas')||document.querySelector('#retis-map-picture'),revision:()=>workspaceClient.revision,enabled:()=>!!runtime.user&&!sessionTransition});
async function persist() {
  // Never save a guest workspace into an account while its saved state loads.
  if(sessionTransition)return false;
  if(RETIS)return persistRetis();
  captureWorkspace();
  const document={version:2,activeWorkspaceId:ui.workspaceId,workspaces:ui.workspaces.map(workspaceSnapshot),settings:{density:ui.density,sidebarCollapsed:ui.sidebarCollapsed}};
  try {
    if(runtime.user){
      const saving=workspaceSave=workspaceClient.save(document);unsavedWork?.changed();
      try{await saving;}finally{if(workspaceSave===saving)workspaceSave=null;unsavedWork?.changed();}
      historyPicture.saved();
    }
    ui.storageError=runtime.user?null:'Sign in to save workspaces.';
  } catch(error) { ui.storageError=error.message;retrySave(error); }
  const status=$('.local-status');
  if(status) {
    status.innerHTML=`${icon(ui.storageError?'clock':'check')} ${label(ui.storageError?'Not saved · session only':'Saved to your account')}`;
    // A save error from the store is shown as it came; the signed-out note and the saved note follow the UI language.
    const note=ui.storageError||'Workspaces follow your Plaza account.';
    if(!ui.storageError||ui.storageError==='Sign in to save workspaces.')setUIAttribute(status,'title',note);
    else {status.title=note;status.removeAttribute('data-ui-attr-title');}
  }
  const toggle=$('.workspace-toggle');
  if(toggle) {toggle.classList.toggle('storage-unavailable',!!ui.storageError);
    if(ui.storageError==='Sign in to save workspaces.')setUIAttribute(toggle,'title',ui.storageError);
    else if(ui.storageError){toggle.title=ui.storageError;toggle.removeAttribute('data-ui-attr-title');}
    // The button's name follows the window's language, as the toolbar's does (#1189).
    else setUIAttribute(toggle,'title','Workspaces · {0}',workspaceName(currentWorkspace()));}
  return !ui.storageError;
}
// A Retis Window opened to choose its Phema asks the Terminal page to add it, until that page says it has.
let adopted=!CHOOSE;
// A Retis Window saves nothing itself: it sends its Browser to the Terminal page, which saves the workspace.
function persistRetis(){
  // A tab in a window of its own sends nothing: the Terminal page keeps its Browser.
  if(ui.browsers[0]?.soloTab)return true;
  captureWorkspace();
  const w=currentWorkspace(),snapshot=w?.browsers.length?workspaceSnapshot(w).browsers[0]:null,b=ui.browsers[0];
  if(snapshot)bus.send('patch',{key:retisKey,snapshot,remoteId:b?remoteIdOf(b.id):null,create:!adopted});
  return true;
}
async function persistPreviewWorkspace(){
  if(RETIS||!runtime.user||sessionTransition)return false;
  captureWorkspace();
  const document={version:2,activeWorkspaceId:ui.workspaceId,workspaces:ui.workspaces.map(workspaceSnapshot),settings:{density:ui.density,sidebarCollapsed:ui.sidebarCollapsed}};
  try{await workspaceClient.save(document);historyPicture.saved();return true;}
  catch{return false;}
}
function loadWorkspace(id) {
  const next=ui.workspaces.find(w=>w.id===id);
  if(!next || next.id===ui.workspaceId)return;
  captureWorkspace();
  closeModal();
  selectWorkspace(next);
  if(SEPARATE())for(const b of ui.browsers)if(!retisOpen.has(b.previewId))b.openWindow=true;
  render();
  $('.workspace-toggle')?.focus();
  toast(ui.storageError?t('{0} loaded. Changes remain in this session.',next.name):t('{0} loaded.',next.name));
}
function submitWorkspaceName(form, create) {
  const input=form.elements.name;
  const name=input.value.trim();
  const conflict=ui.workspaces.some(w=>w.name.toLocaleLowerCase()===name.toLocaleLowerCase() && (create || w.id!==ui.workspaceId));
  const error=!name?'Enter a workspace name.':name.length>60?'Use a name of 60 characters or fewer.':conflict?'A workspace with this name already exists.':create && ui.workspaces.length>=32?'This Terminal supports up to 32 workspaces.':'';
  input.setCustomValidity(error);
  if(error){input.reportValidity();return;}
  if(create) {
    captureWorkspace();
    const w={id:crypto.randomUUID(),name,updatedAt:Date.now(),browsers:[],activeId:null,focus:false,arrange:false,terminalDraft:''};
    ui.workspaces.push(w);
    closeModal();
    selectWorkspace(w);
    render();
    $('.empty-workspace button')?.focus();
    toast(t('{0} created. Choose New Data Browser to add its first page.',name));
  } else {
    currentWorkspace().name=name;
    render();
    renderModal();
    $('#workspace-rename-form input')?.focus();
    toast(ui.storageError?t('Workspace renamed for this session.'):t('{0} renamed and saved.',name));
  }
}
const active = () => ui.browsers.find(b => b.id === ui.activeId);
// Every pop-up is also kept in the notification centre, except passing ones such as waiting seconds ({keep:false}).
// It goes where it will be read first (inside an open dialog) and takes its words there, a frame later when it had to
// move, so a screen reader announces them (above-dialogs.js writeAboveDialogs); its words and its showing come together.
// `body` is the kept notice's detail, read in the notification centre only.
function toast(message,{keep=true,body=''}={}) { writeAboveDialogs(toastNode,()=>{ toastNode.textContent = message; toastNode.classList.add('visible'); clearTimeout(toast.timer); toast.timer = setTimeout(() => toastNode.classList.remove('visible'), 3500); }); if(keep)recordNotice(message,'info',body); }

function canvasBounds() {
  const canvas = $('.window-canvas');
  return { width: canvas?.clientWidth || 1, height: canvas?.clientHeight || 1 };
}
// Phones fill the screen with each window, so there a window's place is neither kept nor used.
const keepsPlaces=()=>!narrowViewport.matches;
/** Where the viewer last left this window's Phema, or null. */
const keptPlace=browser=>{const saved=keepsPlaces()?phemaWindows.get(phemaWindowKey(browser)):null;return hasCanvasPlace(saved)?saved:null;};
// Whether this page draws the canvas: in Separate windows it draws the toolbar only, and a window there has no frame.
const canvasDrawn=()=>!!$('.window-canvas')?.clientWidth;
/** A new window of a Phema with a kept place goes there, clear of the windows already open there; returns that place. */
function placeRemembered(browser){
  const saved=keptPlace(browser);
  if(saved&&canvasDrawn())browser.frame=restoredFrame(saved,ui.browsers.filter(b=>b!==browser).map(b=>b.frame),canvasBounds());
  return saved;
}
/** Keep where the viewer moved or resized a window. Arranging, tiling and fitting a smaller canvas keep nothing. */
function rememberPlace(browser){
  if(browser&&keepsPlaces())phemaWindows.remember(phemaWindowKey(browser),{frame:browser.frame,maximized:ui.focus&&ui.activeId===browser.id});
}
/** After the viewer maximizes the front window or restores it, keep that with its place. */
function rememberMaximized(){
  const browser=active(),saved=keptPlace(browser);
  if(!browser||!keepsPlaces()||(saved?saved.maximized===ui.focus:!ui.focus))return;
  phemaWindows.remember(phemaWindowKey(browser),{frame:saved||browser.frame,maximized:ui.focus});
}
function placeWindow(node, frame, z) {
  if (!node) return;
  Object.assign(node.style, { left:`${frame.x}px`,top:`${frame.y}px`,width:`${frame.width}px`,height:`${frame.height}px`,zIndex:String(z) });
}
let observedCanvas = null;
let observedSize = '';
const canvasObserver = new ResizeObserver(() => {
  const size = `${observedCanvas?.clientWidth}:${observedCanvas?.clientHeight}`;
  if (observedCanvas?.clientWidth && size !== observedSize && !gesture) {
    observedSize = size;
    layoutWindows();
    persist();
  }
});
function layoutWindows() {
  const canvas = $('.window-canvas');
  if (!canvas || !canvas.clientWidth) return;
  if (observedCanvas !== canvas) {
    canvasObserver.disconnect(); observedCanvas=canvas; observedSize=`${canvas.clientWidth}:${canvas.clientHeight}`; canvasObserver.observe(canvas);
  }
  if (ui.arrange && ui.browsers.length) {
    // A short last row is widened to fill it, so three pages leave no corner empty (#892).
    const frames = filledRows(tileFrames(ui.browsers.length, canvasBounds()),canvasBounds());
    ui.browsers.forEach((b,i)=>{b.frame=frames[i]});
    ui.arrange=false;
  }
  const bounds=canvasBounds();
  ui.browsers.forEach((b,i)=>{
    b.frame=normalizeFrame(b.frame || cascadeFrame(i,bounds),bounds);
    const node=canvas.querySelector(`[data-browser="${b.id}"]`);
    placeWindow(node,ui.focus?{x:0,y:0,width:bounds.width,height:bounds.height}:b.frame,b.z);
    // Focus shows one window; the others stay mounted behind it, so switching keeps each Phema's state. Always a
    // true or false: a workspace saved without `focus` gives undefined, and toggle(name, undefined) flips the class.
    node?.classList.toggle('focus-hidden',!!ui.focus&&b.id!==ui.activeId);
  });
}
function bringToFront(id) {
  const b=ui.browsers.find(item=>item.id===id);
  if(!b)return;
  ui.activeId=id; b.z=++topZ;
  document.querySelectorAll('.browser-window').forEach(node=>{
    node.classList.toggle('is-active',node.dataset.browser===id);
    if(node.dataset.browser===id)node.style.zIndex=String(b.z);
  });
  document.querySelectorAll('.window-tabs button').forEach(node=>node.classList.toggle('active',node.dataset.id===id));
  document.querySelectorAll('.browser-nav-item').forEach(node=>node.classList.toggle('active',node.dataset.id===id));
  persist();
}

// Any press inside a window brings it forward, before a panel can keep the press to itself.
document.addEventListener('pointerdown',e=>{
  if(e.button!==0 || ui.modal || gesture)return;
  const windowNode=e.target.closest('.browser-window');
  if(windowNode)bringToFront(windowNode.dataset.browser);
},true);
// A press inside an embedded frame (an agent view, a video) never reaches this page, but the frame takes focus.
// Nothing tells the page when focus moves on to another frame, so it looks while focus stays inside frames.
let framedFocus=null,framedWatch=0;
function followFramedFocus(){
  const frame=document.activeElement;
  if(frame?.tagName!=='IFRAME'){clearInterval(framedWatch);framedWatch=0;framedFocus=null;return;}
  if(frame===framedFocus)return;
  framedFocus=frame;
  const windowNode=frame.closest('.browser-window');
  if(windowNode&&!ui.modal&&!gesture&&windowNode.dataset.browser!==ui.activeId)bringToFront(windowNode.dataset.browser);
}
addEventListener('blur',()=>setTimeout(()=>{followFramedFocus();if(framedFocus&&!framedWatch)framedWatch=setInterval(followFramedFocus,200);}));
document.addEventListener('pointerdown',e=>{
  if(e.button!==0 || ui.modal || gesture)return;
  const windowNode=e.target.closest('.browser-window');
  if(!windowNode)return;
  const resize=e.target.closest('[data-resize-window]');
  const title=e.target.closest('[data-drag-window]');
  const id=windowNode.dataset.browser;
  if(ui.focus || (!resize && (!title || e.target.closest('.window-tools,.layout-approve'))))return;
  const b=active();
  const capture=resize||title;
  gesture={id,node:windowNode,capture,pointerId:e.pointerId,startX:e.clientX,startY:e.clientY,frame:{...b.frame},bounds:canvasBounds(),edge:resize?.dataset.edge,moved:false};
  capture.setPointerCapture(e.pointerId);
  document.body.classList.add('window-manipulating');
  windowNode.classList.add(resize?'is-resizing':'is-dragging');
  if(resize)e.preventDefault();
});
document.addEventListener('pointermove',e=>{
  if(!gesture || gesture.pointerId!==e.pointerId)return;
  const dx=e.clientX-gesture.startX,dy=e.clientY-gesture.startY;
  if(Math.abs(dx)+Math.abs(dy)<3 && !gesture.moved)return;
  gesture.moved=true;
  const b=ui.browsers.find(item=>item.id===gesture.id);
  b.frame=gesture.edge?resizeFrame(gesture.frame,gesture.edge,dx,dy,gesture.bounds):moveFrame(gesture.frame,dx,dy,gesture.bounds);
  placeWindow(gesture.node,b.frame,b.z);
  e.preventDefault();
});
function finishGesture(e) {
  if(!gesture || e.pointerId!==gesture.pointerId)return;
  const g=gesture;
  gesture=null;
  if(e.type==='pointercancel'){
    const b=ui.browsers.find(item=>item.id===g.id);b.frame=g.frame;placeWindow(g.node,b.frame,b.z);
  }else if(g.moved)rememberPlace(ui.browsers.find(item=>item.id===g.id));
  if(g.capture.hasPointerCapture(e.pointerId))g.capture.releasePointerCapture(e.pointerId);
  g.node.classList.remove('is-dragging','is-resizing');
  document.body.classList.remove('window-manipulating');
  ignoreDragClick=g.moved;
  // The pointer's synthetic click follows pointerup synchronously.
  setTimeout(()=>{ignoreDragClick=false},0);
  persist();
}
document.addEventListener('pointerup',finishGesture);
document.addEventListener('pointercancel',finishGesture);
document.addEventListener('click',e=>{
  if(ignoreDragClick){e.preventDefault();e.stopImmediatePropagation();ignoreDragClick=false;}
},true);
document.addEventListener('dblclick',e=>{
  if(RETIS)return;
  const title=e.target.closest('[data-drag-window]');
  if(!title||e.target.closest('.window-tools,.layout-approve'))return;
  ui.activeId=title.dataset.dragWindow;ui.focus=!ui.focus;rememberMaximized();render();
});
document.addEventListener('keydown',e=>{
  const title=e.target.closest('[data-drag-window]');
  if(!title || !e.altKey || !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key) || ui.focus)return;
  e.preventDefault();
  const b=ui.browsers.find(item=>item.id===title.dataset.dragWindow);
  const dx=e.key==='ArrowLeft'?-16:e.key==='ArrowRight'?16:0;
  const dy=e.key==='ArrowUp'?-16:e.key==='ArrowDown'?16:0;
  b.frame=e.shiftKey?resizeFrame(b.frame,'se',dx,dy,canvasBounds()):moveFrame(b.frame,dx,dy,canvasBounds());
  bringToFront(b.id);placeWindow(title.closest('.browser-window'),b.frame,b.z);rememberPlace(b);persist();
});


function miniLayout(layout) {
  return uiHTML`<div class="mini-layout mini-${layout.id}" aria-hidden="true">${layout.panels.slice(0,5).map((p,i)=>uiHTML`<span class="mini-cell cell-${i}">${i===0?uiHTML`<i></i><i></i><i></i>`:''}</span>`).join('')}</div>`;
}

// The command bar's key as this computer names it: ⌘ K on a Mac, Ctrl K elsewhere.
const COMMAND_KEY=browserPlatform()==='mac'?'⌘ K':'Ctrl K';
// Help opens the public guide in the person's browser, in the window's language (S5, Alvin's choice (a)): its address is
// the package's (`docs`, launch_settings.py); a Terminal with none, such as a checkout, has no Help button.
const guideButtonHTML=()=>runtime.docs?uiHTML`<button class="icon-button" data-action="guide" aria-label="Help" title="Help">${icon('book')}</button>`:'';
function openGuide(){
  if(!runtime.docs)return;
  let page;try{page=new URL(currentLocale()==='zh-Hant'?'guide/':'guide/en.html',runtime.docs);}catch{return;}
  if(page.protocol!=='https:')return;
  window.open(page.href,'_blank','noopener');
}
// The Command reference: what the command bar finds, what it runs, and the keys (#727).
function commandReferenceHTML(){
  const finds=['Pages','Instruments','Agents','Workspaces','Recent','Actions'];
  return uiHTML`<div class="settings-body command-reference"><h3>${label('Terminal commands · {0}','⌘/Ctrl K')}</h3><p>Type to search pages, instruments, agents and workspaces.</p><ul class="command-reference-list">${finds.map(name=>uiHTML`<li>${label(name)}</li>`).join('')}</ul><p><kbd>${label('↑↓ choose · Enter open · Tab pages for it · Esc close')}</kbd></p><h3>Actions</h3><ul class="command-reference-list">${SEARCH_ACTIONS.map(action=>uiHTML`<li>${label(action.title)}</li>`).join('')}</ul><h3>Windows</h3><p>Drag the title bar to move a browser and its edges to resize. With the title bar focused, use Alt and arrow keys to move, or Alt Shift and arrow keys to resize.</p></div>`;
}
function renderTerminalCommands() {
  return uiHTML`<div class="terminal-command-menu"><button class="icon-button terminal-command-toggle ${ui.terminalCommandOpen?'is-open':''}" data-action="terminal-command" aria-label="Terminal commands" aria-expanded="${ui.terminalCommandOpen}" aria-controls="terminal-command-panel" ${attribute('title','Terminal commands · {0}',COMMAND_KEY)}>${icon('command')}</button>${ui.terminalCommandOpen?uiHTML`
    <section id="terminal-command-panel" class="terminal-command-panel" aria-label="Terminal command controls">
      <div class="terminal-command-heading"><span>Terminal commands</span><button class="icon-button" data-action="close-terminal-command" aria-label="Close Terminal commands">${icon('close')}</button></div>
      <form id="command-form" class="command-input">${icon('command')}<input id="command" name="command" aria-label="Ticker or command" value="${esc(ui.terminalDraft)}" autocomplete="off" spellcheck="false" maxlength="499" placeholder="Command for the active browser…"/><kbd>${esc(COMMAND_KEY)}</kbd><button type="submit" aria-label="Run command">${icon('arrow')}</button></form><p class="terminal-command-hint">Type to search pages, instruments, agents and workspaces.</p>
      <div class="terminal-command-actions"><button data-action="new" aria-label="New browser">${icon('plus')} New browser</button><button data-action="save" aria-label="Save workspace">${icon('save')} Save workspace</button>${SEPARATE()?'':uiHTML`<button data-action="tile" aria-label="Tile all browsers">${icon('grid')} Tile all browsers</button><button data-action="focus" aria-label="Focus active browser">${icon('expand')} Focus active browser</button>`}<button data-action="help" aria-label="Command reference">${icon('book')} Command reference</button><button data-action="send-feedback" aria-label="Send feedback">${icon('chat')} Send feedback</button></div>
    </section>`:''}</div>`;
}

// A narrow window hides the bell, settings and account buttons: "⋯" shows them as a menu, with the unread count.
// It shows only under 720 px (windows.css).
function renderTopMore() {
  return uiHTML`<span class="top-more"><button class="icon-button top-more-toggle" data-action="top-more" aria-haspopup="menu" aria-expanded="${!!ui.topMoreOpen}" aria-controls="top-more-menu" aria-label="More" title="More"><span aria-hidden="true">⋯</span>${unreadBadgeHTML()}</button>${ui.topMoreOpen?uiHTML`<div class="top-more-menu" id="top-more-menu" role="menu" aria-label="More"><button role="menuitem" data-notices-open>${icon('bell')}<span>Notifications</span>${unreadBadgeHTML()}</button><button role="menuitem" data-action="settings">${icon('settings')}<span>Terminal settings</span></button><button role="menuitem" data-action="plaza">${icon('agents')}<span>Plaza account</span></button></div>`:''}</span>`;
}
function closeTopMore(restoreFocus=false) {
  ui.topMoreOpen=false;
  $('#top-more-menu')?.remove();
  const toggle=$('.top-more-toggle');toggle?.setAttribute('aria-expanded','false');
  if(restoreFocus)toggle?.focus();
}
function closeTerminalCommands(restoreFocus=false) {
  ui.terminalCommandOpen=false;
  $('#terminal-command-panel')?.remove();
  const toggle=$('.terminal-command-toggle');
  toggle?.setAttribute('aria-expanded','false');
  toggle?.classList.remove('is-open');
  if(restoreFocus)toggle?.focus();
}
function openTerminalCommands() {
  // The box opens with what was typed last selected, so typing replaces it (#717).
  closePlazaStatus();ui.terminalCommandOpen=true;render();const box=$('#command');box?.focus();box?.select();
}
function toggleBrowserCommand(b,open=!b.commandOpen) {
  b.commandOpen=open;
  render();
  if(open)$(`#command-${b.id}`)?.focus();
  else $(`[data-action="browser-command"][data-id="${b.id}"]`)?.focus();
}

function render() {
  // Each window's symbol follows the values it shows now, whichever page or message changed them (browserSymbol).
  for(const b of ui.browsers)b.ticker=browserSymbol(b);
  // A workspace that got its first window no longer shows why the starter workspace could not open.
  if(ui.browsers.length)ui.starterFailure=null;
  const operationDrafts=new Map([...document.querySelectorAll('#app [data-browser]')].map(node=>[
    node.dataset.browser,{scope:operationDraftScopes.get(node),fields:captureOperationDrafts(node)}]));
  chartId = 0;
  const sidebarCollapsed=sidebarIsCollapsed();
  document.documentElement.dataset.density = ui.density;
  keepMounted($('#app'));
  $('#app').innerHTML = RETIS ? retisMarkup() : SEPARATE() ? toolbarMarkup() : uiHTML`
    <header class="topbar"><button class="icon-button sidebar-toggle" data-action="toggle-sidebar" ${attribute("aria-label",sidebarCollapsed?"Expand sidebar":"Collapse sidebar")} aria-expanded="${!sidebarCollapsed}" aria-controls="terminal-sidebar">${icon('sidebar')}</button><a class="brand" href="#" aria-label="${esc((runtime.product||'Retis Terminal')+' home')}"><img class="retis-logo" src="./app-icon-192.png" alt="" width="24" height="24"><strong>${esc(runtime.product||'Retis Terminal')}</strong><span class="beta">${esc(runtime.version)}${runtime.channel&&runtime.channel!=='dev'?' · '+esc(runtime.channel):''}</span></a>${sessionNameTagHTML()}
      <div class="top-actions">${statusHTML()}<span class="demo-indicator"><i></i> Beta</span><span class="workspace-control"><button class="icon-button workspace-toggle" data-action="workspaces" aria-label="Workspaces" aria-haspopup="dialog" title="Workspaces · ${esc(workspaceName(currentWorkspace()))}">${icon('layers')}</button></span>${renderTerminalCommands()}${noticeBellHTML()}${guideButtonHTML()}<button class="icon-button" data-action="settings" aria-label="Open settings">${icon('settings')}</button><button class="avatar" data-action="plaza" aria-label="Plaza account">${esc(runtime.user?.name?.slice(0,2).toUpperCase()||'G')}</button>${renderTopMore()}</div>
    </header>
    <div class="app-body ${sidebarCollapsed?'sidebar-collapsed':'sidebar-expanded'}"><aside class="sidebar" id="terminal-sidebar"><div class="sidebar-top"><span class="nav-label">WORKSPACE</span><button class="nav-item selected workspace-nav" data-action="workspaces" aria-label="${esc(workspaceName(currentWorkspace()))}" aria-haspopup="dialog" title="Switch workspace · ${esc(workspaceName(currentWorkspace()))}">${icon('grid')}<span>${esc(workspaceName(currentWorkspace()))}</span><span class="nav-count">${ui.browsers.length}</span></button><button class="nav-item" data-action="agent-workspaces" aria-label="Agent workspaces">${icon('agents')}<span>Agent workspaces</span></button>${sideRail.navHTML()}</div>
      <div class="browser-nav"><div class="nav-label label-row">OPEN BROWSERS<button class="tiny-button" data-action="new" aria-label="Add Data Browser" ${newBrowserState()}>${icon('plus')}</button></div>${ui.browsers.map((b,i)=>uiHTML`<button class="browser-nav-item ${b.id===ui.activeId?'active':''}" data-action="activate" data-id="${b.id}" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}"><span class="browser-number">${String(i+1).padStart(2,'0')}</span><span><strong>${label(shownTitle(b))}</strong><small>${esc(b.ticker)} <span>· Data Browser</span>${runningPhemas().has(browserState(b).phema?.id)?uiHTML` <span class="browser-running">· Running</span>`:''}</small></span></button>`).join('')}${ui.browsers.length?'':uiHTML`<p class="sidebar-empty">Your browsers will appear here.</p>`}<button class="add-browser-link" data-action="new" ${newBrowserState()}>${icon('plus')} New Data Browser</button>${recentClosed.items.length?uiHTML`<div class="arrange-menu recent-closed-menu"><button class="nav-item recent-closed-toggle" data-action="recent-menu" aria-expanded="${!!ui.recentOpen}" aria-controls="recent-closed-list" title="Recently closed">${icon('clock')}<span>Recently closed</span><span class="nav-count">${String(recentClosed.items.length)}</span></button>${ui.recentOpen?uiHTML`<div class="recent-closed-list" id="recent-closed-list" role="menu" aria-label="Recently closed">${recentClosedItems()}</div>`:''}</div>`:''}</div>
      <div class="sidebar-bottom"><button class="nav-item" data-action="settings" aria-label="Terminal settings" title="Terminal settings">${icon('settings')}<span>Terminal settings</span></button><div class="local-status">${icon('check')} Saved to your account</div></div>
    </aside>
    <main class="main" aria-label="Data Browser workspace">${sideRail.panelHTML()}
      <p id="window-help" class="sr-only">Drag the title bar to move a browser and its edges to resize. With the title bar focused, use Alt and arrow keys to move, or Alt Shift and arrow keys to resize.</p><div class="browser-grid window-canvas ${ui.focus?'focused':''} ${ui.browsers.length===1?'single':''}">${ui.browsers.map(renderBrowser).join('')}${ui.browsers.length?'':uiHTML`<div class="empty-workspace">${icon('layers')}<h2>Make room for your next idea.</h2>${runtime.user&&ui.starterFailure?uiHTML`<p role="alert">${label('The starter workspace could not open: {0}',ui.starterFailure)}</p><div class="empty-workspace-actions"><button class="button primary" data-action="starter-retry">Try again</button><button class="button" data-action="new" ${newBrowserState()}>Choose a Phema</button></div>`:uiHTML`${runtime.user?uiHTML`<p>Get layout recommendations from App Consultants, then open one in a Data Browser.</p>`:uiHTML`<p class="signin-first-note">Sign in first to open a Data Browser.</p><button class="button primary" data-action="plaza">Sign in</button>`}<button class="button ${runtime.user?'primary':''}" data-action="new" ${newBrowserState()}>${icon('plus')} Open your first browser</button>`}</div>`}</div>
      <div class="window-tabs" aria-label="Open browser windows">${ui.browsers.map((b,i)=>uiHTML`<button data-action="activate" data-id="${b.id}" class="${b.id===ui.activeId?'active':''}" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}" ${attribute('title','Show {0}',windowName(b))}><span>${String(i+1).padStart(2,'0')}</span>${label(b.design.title)}<small>${esc(b.ticker)}</small></button>`).join('')}</div>
    </main></div>`;
  applySessionName();
  if(RETIS)applyRetisTitle();
  syncHostToolbar();
  fitToolbarWords();sizeStripToWords();
  for(const b of ui.browsers){
    const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);if(!node)continue;
    const scope=JSON.stringify([b.customLayout?.id,b.customLayout?.revision,b.customLayout?.composition,b.layoutId]);
    const previous=operationDrafts.get(b.id);
    if(previous?.scope===scope)restoreOperationDrafts(node,previous.fields);
    operationDraftScopes.set(node,scope);
  }
  layoutWindows();
  for(const b of ui.browsers)mountPhemaEdit(document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`),b);
  
  persist();
  syncHere(ui.browsers.filter(b=>!b.unsupportedLayout));
  previews.schedule();
  tickStatus();
  if(SEPARATE()||ui.browsers.some(b=>b.openWindow))openPendingWindows();
}

document.addEventListener('focusout',event=>{if(event.target.matches?.('[data-requirement-source],[data-source-type]'))setTimeout(renderData,0);});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&event.target.matches?.('[data-requirement-source],[data-source-type]'))setTimeout(()=>event.target.blur(),0);});

installLayoutTabs(()=>{syncHere(ui.browsers);renderData();persist();},id=>ui.workspaces.flatMap(w=>w.browsers).find(b=>b.id===id),tabWindowsOffered);
// A Phema's split-container border moved or a panel hidden: the grid's columns change, then the panels redraw.
installSplitters(id=>ui.workspaces.flatMap(w=>w.browsers).find(b=>b.id===id),b=>{const layout=document.querySelector(`[data-browser="${CSS.escape(b.id)}"] .browser-layout`);if(layout)layout.style.cssText=browserLayoutStyle(b);renderData();persist();});
function renderPhemaBrowser(b){
 const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);if(!node)return;
 const toolbar=node.querySelector('.phema-edit-toolbar'),markup=phemaEditToolbar(b);
 if(toolbar)toolbar.outerHTML=markup;else if(markup)node.querySelector('.browser-layout').insertAdjacentHTML('beforebegin',markup);
 const button=node.querySelector('[data-action="browser-edit"]');if(button){button.setAttribute('aria-pressed',String(!!b.editMode));button.innerHTML=b.editMode?'✓':'⚙';setUIAttribute(button,'aria-label',b.editMode?'Exit browser edit mode':'Enter browser edit mode');setUIAttribute(button,'title',b.editMode?'Done editing':'Phema Edit');}
 const title=node.querySelector('.browser-title-line strong');if(title)title.innerHTML=label(b.design.title);
 const layout=node.querySelector('.browser-layout');layout.style.cssText=browserLayoutStyle(b);layout.className='browser-layout layout-'+layoutKind(b.layoutId)+(b.design.layout.columns===12?' composed-browser-layout':'')+(usesFreePlacement(b.design.layout)?' free-placement':'');
 renderData();persist();syncHere(ui.browsers);
}
// An agent view whose calls have all answered is a good moment to keep its picture (workspace-previews.js).
document.addEventListener('phemacast:agent-view-settled',()=>previews.schedule());
document.addEventListener('browser:phema-edited',event=>{const b=ui.browsers.find(b=>b.id===event.detail?.id);if(b)renderPhemaBrowser(b);});
// A window's status, counting the seconds while its content resolves (#733). `statusSince` is when its status key last
// changed, kept on the Browser in memory only (the workspace saves named fields, never these).
function windowStatus(b){
  const value=layoutFetchStatus(browserState(b),(browserState(b).entry?.design.dataRequirements||b.design.dataRequirements).filter(r=>!browserState(b).visibleRequirementIds||browserState(b).visibleRequirementIds.includes(r.id)));
  if(b.statusKey!==value.key){b.statusKey=value.key;b.statusSince=Date.now();}
  return countedStatus(value,b.statusSince);
}
// The seconds tick once a second only while some window's content is resolving; it redraws the status lines alone.
let statusTick=null;
function tickStatus(){
  const busy=ui.browsers.filter(b=>!ownWindow(b)&&b.statusKey==='Resolving content');
  if(!busy.length){clearInterval(statusTick);statusTick=null;return;}
  if(!statusTick)statusTick=setInterval(()=>{
    for(const b of ui.browsers){
      if(b.statusKey!=='Resolving content'||ownWindow(b))continue;
      const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"] .layout-fetch-status`);if(node)updateStatus(node,windowStatus(b),b.id);
    }
    if(!ui.browsers.some(b=>!ownWindow(b)&&b.statusKey==='Resolving content')){clearInterval(statusTick);statusTick=null;}
  },1000);
}
function renderData() {
  // A window whose symbol changed redraws whole, so its title, sidebar row and tab name follow (#1124, #1016); render()
  // sets b.ticker and calls nothing that comes back here.
  if(ui.browsers.some(b=>!ownWindow(b)&&b.ticker!==browserSymbol(b))){render();return;}
  previews.schedule();
  // Source updates only replace data panels; chrome, command inputs and active
  // pointer captures retain their DOM identity and user interaction state.
  for(const b of ui.browsers){
    
    const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);
    if(!node||b.unsupportedLayout||ownWindow(b))continue;
    const container=node.querySelector('.browser-layout');
    if(phemaEditGesture(b))continue;
    refreshPanels(container,renderBrowserPanels(b));
    mountPhemaEdit(node,b);
    node.dataset.uiLocale=b.uiLanguage||'';node.dataset.phemaUi=JSON.stringify(uiBundle(b.customLayout)||{});applyUI(node);
    const company=node.querySelector('.browser-company');if(company)company.textContent=browserCompany(b);
    const count=node.querySelector('[data-requirement-count]');if(count)count.innerHTML=label('{0} data requirements',(browserState(b).entry?.design.dataRequirements||b.design.dataRequirements).length);
    const status=node.querySelector('.layout-fetch-status'),value=windowStatus(b);if(status){updateStatus(status,value,b.id);}
  }
  tickStatus();
}

// A window's name in its title-bar labels: the Phema's name in the window's language (its own catalog), with the
// symbol when it has one, so a Phema without a symbol never leaves a blank in the label.
const windowName=b=>{const symbol=String(b.ticker||'').trim(),title=shownTitle(b);return symbol?message('{0} · {1}',message(title),symbol):message(title);};
// The caption an agent view gave its window ("<strategy> - 策略監看"), else the Phema's name (#1032). The view sends it on
// each mount (agent-view-presentation.js); it is kept on the Browser in memory, for the page it was given for.
const captionFor=b=>String(b.customLayout?.id||'')+'|'+String(b.design?.title||'');
const shownTitle=b=>b.viewCaption&&b.viewCaptionFor===captionFor(b)?b.viewCaption:b.design.title;
document.addEventListener('phemacast:view-caption',event=>{
  const id=event.target?.closest?.('[data-browser]')?.dataset.browser,b=ui.browsers.find(b=>b.id===id),title=event.detail?.title;
  if(!b||typeof title!=='string'||!title.trim())return;
  b.viewCaption=title.trim().slice(0,200);b.viewCaptionFor=captionFor(b);
});
function renderBrowser(b) {
  if(ownWindow(b))return ownWindowPlaceholder(b);
  if(b.soloTab)return soloTabWindow(b);
  if(b.unsupportedLayout)return uiHTML`<article class="browser-window" data-browser="${b.id}"><header class="browser-chrome" data-drag-window="${b.id}"><strong>Unsupported saved layout</strong><button data-action="close" data-id="${b.id}">Close</button></header><div class="settings-body"><p>The original layout has been preserved. Export this workspace to recover or migrate it.</p></div></article>`;
  // Render the consultant's actual DBL proposal, rather than choosing a layout
  // inside the browser. The registry only supplies display metadata.
  const def = {

    name: shownTitle(b),
    columns: b.design.layout.columns,
    areas: b.design.layout.areas,
    panels: b.design.layout.children.map(node => ({
      ...node, type: (node.type === 'phemar'||node.template==='pulse-chat') ? 'discussion' : node.template,
    })),
    requirements: browserState(b).entry?.design.dataRequirements||b.design.dataRequirements,
  };
  const inst = {name:browserCompany(b)};

  return uiHTML`<article class="browser-window ${b.id===ui.activeId?'is-active':''}" data-browser="${b.id}" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}" data-ui-locale="${esc(b.uiLanguage||'')}" aria-label="${esc(def.name)} browser ${esc(b.ticker)}">
    <header class="browser-chrome" data-drag-window="${b.id}" tabindex="0" ${attribute('aria-label','Move browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} aria-describedby="window-help" title="Drag to move. Double-click to maximize. Alt + arrows to move; Alt + Shift + arrows to resize."><button class="browser-title" data-action="activate" data-id="${b.id}"><span class="window-icon">${icon(layoutIcon[b.layoutId])}</span><span class="browser-identity"><span class="browser-title-line"><strong>${label(def.name)}</strong><span class="symbol-tag">${esc(b.ticker)}</span><small class="browser-instance">· Browser ${ui.browsers.indexOf(b)+1}</small></span><small class="browser-subtitle"><span class="browser-company instrument-name" title="${esc(inst?.name || (b.layoutId==='portfolio'?'Main portfolio':b.layoutId==='comparison'?'Peer comparison':''))}">${esc(inst?.name || (b.layoutId==='portfolio'?'Main portfolio':b.layoutId==='comparison'?'Peer comparison':''))}</span></small></span></button><span class="layout-fetch-status" role="status" title="${esc(windowStatus(b).detail)}">${fetchStatusHTML(windowStatus(b),b.id)}</span><div class="window-tools">${b.layoutConflict?uiHTML`<button class="icon-button" data-action="review-layout-update" data-id="${esc(b.id)}" title="Review layout update" aria-label="Review layout update">!</button>`:''}${linkChipHTML(b,{esc,attribute,label})}<button class="icon-button" data-phema-permissions="${esc(b.id)}" aria-label="Phema permissions" title="Phema permissions">♧</button><button class="icon-button" data-content-settings="${esc(b.id)}" aria-label="Phema content" title="Phema content">▣</button><button class="icon-button" data-action="browser-language" data-id="${b.id}" aria-label="Browser language" title="Browser language">${icon('globe')}</button><button class="icon-button" data-action="browser-edit" data-id="${b.id}" ${attribute("aria-label",b.editMode?"Exit browser edit mode":"Enter browser edit mode")} aria-pressed="${!!b.editMode}" ${attribute("title",b.editMode?"Done editing":"Phema Edit")}>${b.editMode?'✓':'⚙'}</button><button class="icon-button ${b.commandOpen?'is-open':''}" data-action="browser-command" data-id="${b.id}" ${attribute("aria-label",b.commandOpen?"Hide command bar for browser {0}":"Show command bar for browser {0}",ui.browsers.indexOf(b)+1)} aria-expanded="${b.commandOpen}" aria-controls="command-form-${b.id}" ${attribute("title",b.commandOpen?"Hide browser command bar":"Show browser command bar")}>${icon('command')}</button><button class="icon-button" data-action="reload-phema" data-id="${b.id}" aria-label="Reload Phema" title="Reload Phema">${icon('refresh')}</button><button class="icon-button" data-action="change-layout" data-id="${b.id}" ${attribute('aria-label','Change layout of browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} title="Change layout">${icon('sparkle')}</button><button class="icon-button" data-action="duplicate" data-id="${b.id}" ${attribute('aria-label','Duplicate browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} title="Duplicate browser">${icon('copy')}</button>${saveButtonHTML(b)}${introButtonHTML(b)}<button class="icon-button" data-action="maximize" data-id="${b.id}" ${attribute('aria-label','Focus browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} title="Focus browser">${icon('expand')}</button>${ownWindowTool(b)}<button class="icon-button close-browser" data-action="close" data-id="${b.id}" ${attribute('aria-label','Close browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} title="Close browser">${icon('close')}</button></div></header>
    ${b.commandOpen?uiHTML`<form id="command-form-${b.id}" class="browser-command-form command-input" data-browser-id="${b.id}">${icon('command')}<input id="command-${b.id}" name="command" aria-label="Command for browser ${ui.browsers.indexOf(b)+1}" value="${esc(b.commandDraft)}" placeholder="Ticker or command…" autocomplete="off" spellcheck="false" maxlength="499"/><button type="submit" aria-label="Run command in browser ${ui.browsers.indexOf(b)+1}">${icon('arrow')}</button><button type="button" data-action="browser-command" data-id="${b.id}" aria-label="Hide command bar for browser ${ui.browsers.indexOf(b)+1}">${icon('close')}</button></form>`:''}


    ${phemaEditToolbar(b)}
    <div class="browser-layout layout-${layoutKind(b.layoutId)} ${b.design.layout.columns===12?'composed-browser-layout':''} ${usesFreePlacement(b.design.layout)?'free-placement':''}" style="${esc(browserLayoutStyle(b))}">${renderBrowserPanels(b)}</div>
    ${b.showRequirements?renderRequirements(def):''}
    <footer class="browser-footer"><button data-action="requirements" data-id="${b.id}">${icon('layers')} <span data-requirement-count>${label('{0} data requirements',def.requirements.length)}</span> ${icon('down')}</button><span>Source timestamps in each panel</span></footer>
    ${ui.focus?'':['n','s','e','w','ne','nw','se','sw'].map(edge=>uiHTML`<div class="resize-handle resize-${edge}" data-resize-window="${b.id}" data-edge="${edge}" aria-hidden="true"></div>`).join('')}
  </article>`;
}

// A Retis Window: its one Browser filling the window, without the Terminal's top bar and sidebar.
function retisMarkup(){
  return uiHTML`<div class="app-body retis-body"><main class="main" aria-label="Retis Window"><div class="browser-grid window-canvas focused single">${ui.browsers.map(renderBrowser).join('')}${ui.browsers.length?'':CHOOSE?uiHTML`<div class="empty-workspace">${icon('layers')}<h2>Choose a Phema for this window.</h2><button class="button" data-action="new">Choose a Phema</button></div>`:uiHTML`<div class="empty-workspace">${icon('layers')}<h2>This Phema is no longer open in its Terminal window.</h2><p>Close this window, or open the Phema again from the Terminal.</p></div>`}</div></main></div>`;
}
// The window's name in the system's window list and taskbar: the Terminal window's name, then the Phema's name and symbol
// (Alvin, 2026-12-16: "<Window Name> - <Phema Name>", without Retis Terminal).
// The name reads as the window's header does, in the owner's words for the window's language (12-10 walk: in Chinese
// most windows were titled in English).
function applyRetisTitle(){
  const title=document.querySelector('title'),b=ui.browsers[0];if(!title)return;
  delete title.dataset.uiKey;delete title.dataset.uiArgs;
  const named=what=>[sessionName(),what].filter(Boolean).join(' - ');
  if(PANEL){title.textContent=named(t('Terminal settings'));return;}
  const tab=b?.soloTab&&b.design?.layout?.tabbedView?.tabs.find(x=>x.id===b.soloTab);
  const node=b&&document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`),say=text=>text&&node?scopedTranslate(node,text):text;
  const name=b?[say(String(b.design?.title||'').trim()),say(String(tab?.title||'').trim())||String(b.ticker||'').trim()].filter(Boolean).join(' · '):'';
  title.textContent=named(name||(CHOOSE?t('Choose a Phema'):''))||t('Retis Window');
}
// Open this Browser in a Retis Window of its own (the Terminal page), or put it back in the Terminal window (a Retis Window).
function ownWindowTool(b){
  if(RETIS&&layoutMode()==='separate')return '';
  if(RETIS)return uiHTML`<button class="icon-button" data-action="bring-back" data-id="${b.id}" aria-label="Back into the Terminal window" title="Back into the Terminal window">${icon('popin')}</button>`;
  return uiHTML`<button class="icon-button" data-action="pop-out" data-id="${b.id}" ${attribute('aria-label','Open {0} in its own window',windowName(b))} title="Open in its own window">${icon('popout')}</button>`;
}
// The canvas keeps the place of a Browser shown in its own Retis Window: it can be moved and resized as before, and
// offers its window, Back into this window, and Close.
function ownWindowPlaceholder(b){
  return uiHTML`<article class="browser-window own-window ${b.id===ui.activeId?'is-active':''}" data-browser="${b.id}" aria-label="${esc(b.design.title)} browser ${esc(b.ticker)}">
    <header class="browser-chrome" data-drag-window="${b.id}" tabindex="0" ${attribute('aria-label','Move browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} aria-describedby="window-help"><button class="browser-title" data-action="show-own-window" data-id="${b.id}"><span class="window-icon">${icon('popout')}</span><span class="browser-identity"><span class="browser-title-line"><strong>${label(b.design.title)}</strong><span class="symbol-tag">${esc(b.ticker)}</span></span></span></button><div class="window-tools"><button class="icon-button" data-action="show-own-window" data-id="${b.id}" aria-label="Show its window" title="Show its window">${icon('popout')}</button><button class="icon-button" data-action="bring-back" data-id="${b.id}" aria-label="Back into this window" title="Back into this window">${icon('popin')}</button><button class="icon-button close-browser" data-action="close" data-id="${b.id}" ${attribute('aria-label','Close browser {0} ({1})',ui.browsers.indexOf(b)+1,windowName(b))} title="Close browser">${icon('close')}</button></div></header>
    <div class="own-window-note"><p>Shown in its own Retis Window.</p><div class="own-window-actions"><button class="button" data-action="show-own-window" data-id="${b.id}">Show window</button><button class="button" data-action="bring-back" data-id="${b.id}">Back into this window</button></div></div>
    ${ui.focus?'':['n','s','e','w','ne','nw','se','sw'].map(edge=>uiHTML`<div class="resize-handle resize-${edge}" data-resize-window="${b.id}" data-edge="${edge}" aria-hidden="true"></div>`).join('')}
  </article>`;
}
// A tab of a Browser on the Terminal page in a Retis Window of its own (popOutTab): its Phema's and its own names, the
// way back, and the tab's panels filling the window.
function soloTabWindow(b){
  const tab=b.design.layout.tabbedView?.tabs.find(x=>x.id===b.soloTab);
  return uiHTML`<article class="browser-window is-active" data-browser="${b.id}" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}" data-ui-locale="${esc(b.uiLanguage||'')}"><header class="browser-chrome"><button class="browser-title" data-action="activate" data-id="${b.id}"><span class="window-icon">${icon('popout')}</span><span class="browser-identity"><span class="browser-title-line"><strong>${label(b.design.title)}</strong>${tab?uiHTML`<span class="symbol-tag">${label(tab.title)}</span>`:''}</span></span></button><div class="window-tools"><button class="icon-button" data-action="bring-back" data-id="${b.id}" aria-label="Back into the Terminal window" title="Back into the Terminal window">${icon('popin')}</button></div></header>
    <div class="browser-layout layout-${layoutKind(b.layoutId)} ${b.design.layout.columns===12?'composed-browser-layout':''} ${usesFreePlacement(b.design.layout)?'free-placement':''}" style="${esc(browserLayoutStyle(b))}">${renderBrowserPanels(b)}</div></article>`;
}

// Separate windows: the Retis Terminal toolbar (decision 2) in place of the top bar and sidebar, and below it, when
// the toolbar's window has the room, this workspace's windows with Show, Open and Close.
function toolbarMarkup(){
  const w=currentWorkspace(),closed=ui.browsers.filter(b=>!retisOpen.has(b.previewId)).length;
  // Every Phema of this workspace in one dropdown (Alvin, 2026-12-01: "the horizontal window tabs on the toolbar is
  // unpractical if windows more than 2. use dropdown to display all open windows"): its number, name and symbol, open
  // or closed; choosing one shows or opens its window, × closes it, and closed ones can be restored together.
  const opened=ui.browsers.length-closed;
  const items=ui.browsers.map((b,i)=>{const open=retisOpen.has(b.previewId);return uiHTML`<div class="retis-chip ${open?'is-open':'is-closed'}" role="none" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}"><button role="menuitem" class="retis-chip-main" data-action="show-own-window" data-id="${b.id}" ${attribute('title',open?'Show {0}':'Open {0}',windowName(b))}><span class="browser-number">${String(i+1).padStart(2,'0')}</span><span class="retis-chip-name">${label(b.design.title)}</span>${b.ticker?uiHTML`<span class="symbol-tag">${esc(b.ticker)}</span>`:''}<small class="retis-chip-state">${open?label('In its own window'):label('Closed')}</small></button><button class="icon-button retis-chip-close" data-action="close" data-id="${b.id}" ${attribute('aria-label','Close browser {0} ({1})',i+1,windowName(b))} title="Close browser">${icon('close')}</button></div>`;}).join('');
  const chips=uiHTML`<div class="arrange-menu retis-windows-menu"><button class="toolbar-button retis-windows-button" data-action="windows-menu" aria-haspopup="menu" aria-expanded="${!!ui.windowsOpen}" data-open="${opened}" data-total="${ui.browsers.length}" ${attribute('title','{0} of {1} windows open',opened,ui.browsers.length)}>${icon('popout')}<span>Windows</span><span class="retis-windows-count">${opened}/${ui.browsers.length}</span></button>${ui.windowsOpen?uiHTML`<div class="arrange-panel retis-windows-panel" role="menu" aria-label="Open windows">${items||uiHTML`<p class="retis-empty">No Phema is open. New Data Browser opens one in a window of its own.</p>`}${closed?uiHTML`<button class="retis-windows-restore" data-action="open-all-windows">${label('Restore {0} windows',closed)}</button>`:''}</div>`:''}</div>`;
  const rows=ui.browsers.map((b,i)=>{const open=retisOpen.has(b.previewId);return uiHTML`<div class="retis-window-row ${open?'is-open':'is-closed'}" data-phema-ui="${esc(JSON.stringify(uiBundle(b.customLayout)||{}))}"><span class="browser-number">${String(i+1).padStart(2,'0')}</span><strong class="retis-row-name">${label(b.design.title)}</strong>${b.ticker?uiHTML`<span class="symbol-tag">${esc(b.ticker)}</span>`:''}<span class="retis-row-state">${open?label('In its own window'):label('Closed')}</span><button class="button" data-action="show-own-window" data-id="${b.id}">${open?label('Show'):label('Open')}</button><button class="icon-button" data-action="close" data-id="${b.id}" ${attribute('aria-label','Close browser {0} ({1})',i+1,windowName(b))} title="Close browser">${icon('close')}</button></div>`;}).join('');
  // With only their icons (fitToolbarWords) the buttons' words are hidden: each button keeps a name and a tooltip of its
  // own, in the viewer's language.
  return uiHTML`<header class="topbar retis-toolbar"><span class="brand" ${attribute('title','Retis Terminal {0}',runtime.version||'')}><img class="retis-logo" src="./app-icon-192.png" alt="" width="24" height="24"><strong>Retis Terminal</strong></span>${sessionNameTagHTML()}
    <button class="toolbar-button" data-action="workspaces" aria-haspopup="dialog" ${attribute('title','Workspaces · {0}',workspaceName(w))}>${icon('layers')}<span>${esc(workspaceName(w))}</span></button>
    <button class="toolbar-button" data-action="new" aria-label="New Data Browser" ${runtime.user?attribute('title','New Data Browser'):newBrowserState()}>${icon('plus')}<span>New Data Browser</span></button>
    <button class="toolbar-button" data-action="agent-workspaces" aria-label="Agent workspaces" title="Agent workspaces">${icon('agents')}</button>${sideRail.toolbarHTML()}
    ${chips}
    <div class="arrange-menu"><button class="toolbar-button" data-action="arrange-menu" aria-haspopup="menu" aria-expanded="${!!ui.arrangeOpen}" aria-label="Arrange" title="Arrange">${icon('grid')}<span>Arrange</span></button>${ui.arrangeOpen?uiHTML`<div class="arrange-panel" role="menu"><button role="menuitem" data-action="tile-windows">Tile on this screen</button>${screenList&&screenList.length>1?uiHTML`<button role="menuitem" data-action="tile-every-screen">Tile on every screen</button>`:''}<button role="menuitem" data-action="gather-windows">Gather here</button>${screenList||typeof getScreenDetails!=='function'?'':uiHTML`<button role="menuitem" data-action="use-all-screens">Use all screens…</button>`}<button role="menuitem" data-action="layout-single">One window</button>${STRIP||HOST?'':uiHTML`<button role="menuitem" data-action="toolbar-small">Make the toolbar small</button>`}</div>`:''}</div>${recentClosed.items.length?uiHTML`<div class="arrange-menu"><button class="toolbar-button" data-action="recent-menu" aria-haspopup="menu" aria-expanded="${!!ui.recentOpen}" title="Recently closed">${icon('clock')}<span>${String(recentClosed.items.length)}</span></button>${ui.recentOpen?uiHTML`<div class="arrange-panel" role="menu" aria-label="Recently closed">${recentClosedItems()}</div>`:''}</div>`:''}
    <div class="top-actions">${statusHTML()}<span class="local-status" title="Workspaces follow your Plaza account.">${icon('check')}</span>${renderTerminalCommands()}${noticeBellHTML()}${guideButtonHTML()}<button class="icon-button" data-action="settings" aria-label="Open settings">${icon('settings')}</button><button class="avatar" data-action="plaza" aria-label="Plaza account">${esc(runtime.user?.name?.slice(0,2).toUpperCase()||'G')}</button>${renderTopMore()}</div>
  </header>
  <main class="retis-toolbar-body" aria-label="Open windows">${awayNote()}<div class="retis-list-head"><h2>${label('Windows in {0}',workspaceName(w))}</h2>${closed?uiHTML`<button class="button" data-action="open-all-windows">${label('Restore {0} windows',closed)}</button>`:''}</div>${ui.browsers.length?layoutMapHTML(640,240,'retis-map'):''}${rows||uiHTML`<p class="retis-empty">No Phema is open. New Data Browser opens one in a window of its own.</p>`}</main>${STRIP&&!HOST?uiHTML`<button type="button" class="retis-strip-note" data-action="fit-strip">This window is the Retis Terminal toolbar. Click here to make it a strip again.</button>`:''}${layoutMapHTML(480,300,'retis-map retis-map-picture','retis-map-picture')}`;
}
// A click outside the toolbar's menus, or Escape, closes them.
document.addEventListener('click',event=>{
  if(!(ui.windowsOpen||ui.arrangeOpen||ui.recentOpen)||event.target.closest?.('.arrange-menu'))return;
  ui.windowsOpen=ui.arrangeOpen=ui.recentOpen=false;render();
});
document.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||!(ui.windowsOpen||ui.arrangeOpen||ui.recentOpen)||document.querySelector('dialog[open]'))return;
  ui.windowsOpen=ui.arrangeOpen=ui.recentOpen=false;render();
});
// The toolbar's buttons in Separate windows; true when handled here.
function separateAction(action,b,el){
  if(action==='arrange-menu'){ui.arrangeOpen=!ui.arrangeOpen;ui.recentOpen=false;ui.windowsOpen=false;render();return true;}
  if(action==='recent-menu'){ui.recentOpen=!ui.recentOpen;ui.arrangeOpen=false;ui.windowsOpen=false;render();return true;}
  // An installed app's window may refuse to size itself, even after a click (Chrome, Alvin 2026-12-03: "current terminal
  // still not a toolbar"): then a strip-sized window of its own takes this Terminal window over, as Make the toolbar
  // small does; a page may size a window it opens.
  // The strip window itself only sizes itself: it is already the smallest a browser allows, and handing over to a
  // window of its own name would open it again (Alvin, 2026-12-03: "the toolbar is gone").
  if(action==='fit-strip'){
    const before=outerHeight;fitStrip({move:true});
    if(APP_WINDOW)setTimeout(()=>{if(SEPARATE()&&outerHeight>=before-4&&innerHeight>STRIP_ROOM)makeToolbarSmall();},400);
    return true;
  }
  if(action==='windows-menu'){ui.windowsOpen=!ui.windowsOpen;ui.arrangeOpen=false;ui.recentOpen=false;render();return true;}
  if(action==='open-all-windows')ui.windowsOpen=false;
  if(['tile-windows','tile-every-screen','gather-windows','use-all-screens','layout-single','toolbar-small'].includes(action))ui.arrangeOpen=false;
  if(action==='tile-every-screen'){tileEveryScreen();render();return true;}
  if(action==='gather-windows'){gatherWindows();render();return true;}
  if(action==='use-all-screens'){loadScreens({ask:true}).then(()=>render());return true;}
  if(action==='put-back'){putBack();render();return true;}
  if(action==='tile-windows'){tileWindows(thisScreen());render();return true;}
  if(action==='layout-single'){setLayout('single').catch(error=>toast(error.message));return true;}
  if(action==='toolbar-small'){makeToolbarSmall();render();return true;}
  if(action==='open-all-windows'){for(const x of ui.browsers)if(!retisOpen.has(x.previewId))x.openWindow=true;render();return true;}
  // New Data Browser opens a new Retis Window to choose its Phema in (decision 7); blocked, the chooser opens here.
  if(action==='new'){if(!runtime.user){signInFirst();return true;}if(!openChooserWindow())openModal('consultant');return true;}
  // Settings and the Plaza account open in a window of their own; Command reference in the front Retis Window, or here.
  if((action==='settings'||action==='plaza')&&openSettingsWindow(action==='plaza'?'plaza':'workspace'))return true;
  if(action==='settings'||action==='plaza'||action==='help'){
    const front=frontWindow();if(!front)return false;
    retisHandles.get(front.previewId)?.focus?.();
    bus.send('dialog',{key:front.previewId,kind:action==='help'?'help':'settings',tab:action==='plaza'?'plaza':'workspace'});
    return true;
  }
  return false;
}
// Terminal settings in a window of their own; it opens on the chosen tab, or comes forward when it is open already.
function openSettingsWindow(tab){
  const win=terminalWindow();if(!win)return false;
  const width=Math.min(820,(screen.availWidth||1280)-40),height=Math.min(680,(screen.availHeight||800)-60);
  const at=belowStrip({left:(screen.availLeft||0)+Math.max(20,((screen.availWidth||1280)-width)/2),top:(screen.availTop||0)+80,width,height});
  const url=retisURL(win,'settings')+'&panel=settings&tab='+encodeURIComponent(tab);
  const handle=window.open(url,retisName(win,'settings'),`popup,width=${Math.round(at.width)},height=${Math.round(at.height)},left=${Math.round(at.left)},top=${Math.round(at.top)}`);
  if(!handle)return false;
  try{handle.focus();}catch{}
  bus.send('raise',{key:'settings'});
  return true;
}
// The Retis Window in front, when it is still open.
function frontWindow(){
  const b=ui.browsers.find(x=>x.previewId===frontKey);
  return b&&retisOpen.has(b.previewId)?b:null;
}
// A frame the canvas drew (a window can't be smaller than 360 x 280 there); the toolbar page draws no canvas.
const drawnFrame=frame=>frame&&frame.width>=360&&frame.height>=280?frame:null;
// The size a Phema was last left at: its own window's in Separate windows, else its window's on the canvas.
function lastSize(b){
  const saved=keepsPlaces()?phemaWindows.get(phemaWindowKey(b)):null,size=saved?.own||(hasCanvasPlace(saved)?saved:null);
  return size?{width:size.width,height:size.height}:null;
}
// A new Retis Window's size: what its window has on the canvas, else its Phema's last size, else 900 x 640, within
// the screen (Alvin, 2026-12-03: "the size should fit the same phema's last size").
function newWindowSize(b){
  const size=drawnFrame(b.frame)||lastSize(b)||{width:900,height:640},on=thisScreen();
  return {width:Math.round(Math.max(420,Math.min(size.width,on.availWidth-40))),height:Math.round(Math.max(300,Math.min(size.height,on.availHeight-60)))};
}
// Where the windows open on a screen are, relative to its usable area: this workspace's Retis Windows and the New
// windows still choosing their Phema.
function takenOn(on,except){
  const rects=[];
  for(const x of ui.browsers){
    const p=x.placement;
    if(x!==except&&retisOpen.has(x.previewId)&&p?.rect&&sameScreen(p.screen,on))rects.push(p.rect);
  }
  for(const [key,p] of chooserAt)if(choosing.has(key)&&sameScreen(p.screen,on))rects.push(p.rect);
  return rects;
}
// Where a new window with no place of its own opens on this screen: 80 px in from the top left, below the toolbar's
// strip, moved 28 px down and right past each window already open there (Alvin, 2026-12-03: "make it in a different
// location if there is already one").
function newSpot(size,except){
  const on=thisScreen(),bottom=stripBottom(),top=bottom==null?0:Math.max(0,Math.min(on.availHeight-240,bottom+6-on.availTop));
  const area={width:on.availWidth,height:on.availHeight-top};
  const taken=takenOn(on,except).map(r=>({...r,y:r.y-top}));
  const rect=restoredFrame({x:80,y:Math.max(0,80-top),width:Math.min(size.width,area.width),height:Math.min(size.height,area.height)},taken,area);
  return {left:on.availLeft+rect.x,top:on.availTop+top+rect.y,width:rect.width,height:rect.height,screen:on,rect:{...rect,y:rect.y+top}};
}
// Open Browser b in a Retis Window of its own: where it last was on this screen, else where the viewer last left its
// Phema's own window, else at the next free place (newSpot), at its Phema's last size.
function openOwnWindow(b,index=0){
  const win=terminalWindow();if(!win||!b?.previewId)return false;
  const {width,height}=newWindowSize(b);
  // Its own place: the one it had when its Terminal window last closed (reopenLastWindows), else the one its Phema's
  // window was last left at. The viewer put it there, so it may sit over the toolbar's strip as it did.
  const restored=!b.openAt&&!!b.placement?.rect,kept=restored||!b.openAt&&placeKeptOwn(b);
  const place=b.openAt?belowStrip({...b.openAt,width,height}):kept?placeFor(b,index,{width,height}):newSpot({width,height},b);
  delete b.openAt;
  const handle=window.open(retisURL(win,b.previewId),retisName(win,b.previewId),`popup,width=${Math.round(place.width)},height=${Math.round(place.height)},left=${Math.round(place.left)},top=${Math.round(place.top)}`);
  if(!handle){b.windowBlocked=true;return false;}
  b.windowBlocked=false;retisHandles.set(b.previewId,handle);missingSince.set(b.previewId,Date.now()+8000);
  // Where it opens, until it says where it is, so the next new window opens clear of it.
  b.placement=place.rect?{...(b.placement||{}),open:true,screen:{...place.screen},rect:{...place.rect}}:{...(b.placement||{}),open:true};
  // Opened away from its own screen, which is missing: its saved place stays until the person moves the window.
  if(place.away)expectPlace.set(b.previewId,place);else{expectPlace.delete(b.previewId);awayFrom.delete(b.previewId);}
  // window.open sizes the page: its frame is set to this place once it is up. The Terminal chose this place, so it is
  // not kept as its Phema's until the person moves or resizes the window (untouched).
  if(!place.away){const fit={x:Math.round(place.left),y:Math.round(place.top),width:Math.round(place.width),height:Math.round(place.height)};fitOnce.set(b.previewId,fit);untouched.set(b.previewId,fit);}
  return true;
}
// A new window of a Phema (no place of its own yet) takes the place the viewer last left that Phema's own window at:
// on its screen, or on this one at the same place when that screen is missing (placeFor), clear of the windows open
// there. A restored workspace, Recently closed and Open all bring their own place. Nothing else moves (Alvin, 2026-11-27).
function placeKeptOwn(b){
  if(b.placement?.rect||!keepsPlaces())return false;
  const key=phemaWindowKey(b),own=phemaWindows.get(key)?.own;if(!own)return false;
  const on=matchScreen(own.screen)||thisScreen();
  const rect=restoredFrame(own,takenOn(own.screen,b),{width:on.availWidth,height:on.availHeight});
  b.placement={...(b.placement||{}),open:true,screen:{...own.screen},rect};
  return true;
}
// Keep where a Phema's own window is, for its next new window (placeKeptOwn): never a place the Terminal chose.
function rememberOwnPlace(b){
  if(b?.placement?.rect&&b.placement.screen&&keepsPlaces()&&!untouched.has(b.previewId))phemaWindows.rememberOwn(phemaWindowKey(b),b.placement);
}
// The windows an open, Separate windows or Open all asked for. The browser opens one per click unless pop-ups are
// allowed for this address; the others stay closed in the toolbar, and one line says how to allow them (decision 5).
function openPendingWindows(){
  const pending=ui.browsers.filter(b=>b.openWindow);if(!pending.length)return;
  let blocked=0;
  pending.forEach((b,i)=>{b.openWindow=false;if(openOwnWindow(b,i))retisOpen.add(b.previewId);else blocked++;});
  // In One window a Phema whose window was blocked comes back onto the canvas (watchRetisWindows says so).
  if(blocked&&SEPARATE())toast(t('Your browser blocked {0} windows. Allow pop-ups for {1}, then open them from the toolbar.',String(blocked),location.host));
  if(blocked<pending.length){persist();setTimeout(()=>render(),0);}
}
// The Phemas of this Terminal window that were in windows of their own when it last closed open in them again, where
// they were: each Phema in Separate windows, and each one popped out of the canvas in One window (Alvin, 2026-12-03:
// "terminal close and reopen doesn't keep last opened windows"; decision 3 had a browser wait for Restore). A window
// still open (the page only reloaded, or its toolbar took the window over) stays as it is. A browser that blocks
// pop-ups opens none without a click: Separate windows keeps them closed in the toolbar, with Restore, and One window
// puts them back on the canvas. A phone shows one window.
async function reopenLastWindows(){
  if(RETIS||PHONE||!terminalWindow()||windowHandedOver())return;
  const wanted=ui.browsers.filter(b=>b.placement?.open===true),tabbed=ui.browsers.filter(b=>b.poppedTabs);if(!wanted.length&&!tabbed.length)return;
  const open=SEPARATE()?retisOpen:await openRetisWindows(terminalWindow());if(!open)return;
  for(const b of wanted)if(!open.has(b.previewId))b.openWindow=true;
  // A tab that was in a window of its own opens in one again; one the browser blocks is back in its Browser.
  for(const b of tabbed)for(const [tab,key] of Object.entries(b.poppedTabs))if(!open.has(key)&&(SEPARATE()||!openTabWindow(b,key)))undock(b,tab);
}
// An AI app's open in Separate windows fails when the browser blocks its window (decision 8): the Phema is taken out
// again and the app is told how to let it open.
function aiWindowOpened(b){
  if(!SEPARATE()||!b?.windowBlocked)return;
  ui.browsers=ui.browsers.filter(x=>x!==b);if(ui.activeId===b.id)ui.activeId=ui.browsers[0]?.id;render();persist();
  throw new Error(t('The browser blocked the new window. Ask the person to allow pop-ups for {0}, then try again.',location.host));
}
// New Data Browser in Separate windows: a new Retis Window where the person chooses the Phema it shows.
function openChooserWindow(){
  if(ui.browsers.length>=12){toast(t('Close a browser before opening another.'));return true;}
  const win=terminalWindow(),key=crypto.randomUUID();if(!win)return false;
  const url=retisURL(win,key)+'&choose=1&workspace='+encodeURIComponent(ui.workspaceId||''),on=thisScreen();
  const at=newSpot({width:Math.min(1000,on.availWidth-80),height:Math.min(720,on.availHeight-120)});
  const handle=window.open(url,retisName(win,key),`popup,width=${Math.round(at.width)},height=${Math.round(at.height)},left=${Math.round(at.left)},top=${Math.round(at.top)}`);
  if(!handle)return false;
  retisHandles.set(key,handle);choosing.set(key,Date.now());chooserAt.set(key,{screen:at.screen,rect:at.rect});
  return true;
}
// The Phema a new Retis Window chose joins this workspace as its Browser.
function addChosen(key,snapshot,remoteId){
  const next=normalizedBrowser(snapshot);if(!next)return;
  if(ui.browsers.length>=12){bus.send('close',{key});toast(t('Close a browser before opening another.'));return;}
  const b=workspaceFromSaved({id:ui.workspaceId,name:'',browsers:[next],activeIndex:0}).browsers[0];
  b.previewId=key;b.placement={open:true};choosing.delete(key);chooserAt.delete(key);retisOpen.add(key);frontKey=key;
  // It takes its Phema's last size where it is, once it says where that is; the Terminal chose that size, not the person.
  const size=lastSize(b);if(size)sizeOnReport.set(key,size);untouched.set(key,'first');
  if(typeof remoteId==='string')retisRemote.set(key,remoteId);
  ui.browsers.push(b);ui.activeId=b.id;
  bus.send('adopted',{key});render();persist();
}
// Tile windows: this workspace's open Retis Windows share this screen evenly; each places itself.
function tileWindows(on=thisScreen(),open=ui.browsers.filter(b=>retisOpen.has(b.previewId)),options={}){
  if(!open.length)return [];
  // The small toolbar keeps its strip at the top of its own screen.
  const reserve=(STRIP||HOST)&&SEPARATE()&&sameScreen(on,thisScreen())?outerFrame().height:0;
  const area={width:on.availWidth,height:Math.max(200,on.availHeight-reserve)},frames=filledRows(tileFrames(open.length,area),area);
  return open.map((b,i)=>placeRetisWindow(b,{x:on.availLeft+frames[i].x,y:on.availTop+reserve+frames[i].y,width:frames[i].width,height:frames[i].height},options));
}
// Make the toolbar small: a small window of its own takes this Terminal window over, and this tab says it may close.
// An installed app's window that handed its Terminal window to a strip-sized toolbar window closes itself, and so does
// a small toolbar that gave its window back to its tab (Return to this tab).
let closeAfterHandover=false;
onWindowHandedOver(({reason}={})=>{if(closeAfterHandover||(TOOLBAR_SMALL&&reason==='return'))setTimeout(()=>{try{window.close();}catch{}},300);});
function makeToolbarSmall(){
  const win=terminalWindow();if(!win)return;
  closeAfterHandover=APP_WINDOW;
  handOverNextRequest(true);
  const url=new URL(location.href);url.search='';url.hash='';url.searchParams.set('terminalWindow',win);url.searchParams.set('toolbar','small');
  const handle=window.open(url.href,'retis-toolbar-'+win,`popup,width=${stripWidth()},height=${TOOLBAR_HEIGHT},left=${Math.round((screen.availLeft||0)+20)},top=${Math.round(screen.availTop||0)}`);
  if(!handle){closeAfterHandover=false;handOverNextRequest(false);toast(t('Your browser blocked the window. Allow pop-ups for {0}, then try again.',location.host));}
}
const TOOLBAR_HEIGHT=60;
const TOOLBAR_WIDTH=1280;  // px: the least the small toolbar is wide (walk 2026-12-09); it grows to its words
// The small toolbar's width: its row with every word shown (fitToolbarWords), at least TOOLBAR_WIDTH and at most its
// screen less 40 px. Only a screen too narrow for the words leaves the buttons with their icons only.
const stripWidth=()=>Math.min(Math.max(TOOLBAR_WIDTH,toolbarWords?toolbarWords+Math.max(0,outerWidth-innerWidth):0),(screen.availWidth||1320)-40);
// The strip takes the width of its words when they change (render, the row's watch), not when the person resizes it.
// It widens at once; it narrows only once its words have stayed narrower for a moment, so a strip that opens while its
// points and Recently closed are still on their way doesn't narrow and widen again as they come.
let stripSizedFor=0,stripNarrowing=0;
function sizeStripToWords(){
  if(!STRIP||HOST||!SEPARATE()||!toolbarWords)return;
  clearTimeout(stripNarrowing);stripNarrowing=0;
  if(Math.abs(toolbarWords-stripSizedFor)<=1)return;
  const width=stripWidth();
  if(width<outerWidth-1){stripNarrowing=setTimeout(()=>{stripNarrowing=0;if(!SEPARATE())return;stripSizedFor=toolbarWords;try{resizeTo(stripWidth(),outerHeight);}catch{}},2000);return;}
  stripSizedFor=toolbarWords;
  if(width>outerWidth+1)try{resizeTo(width,outerHeight);}catch{}
}
// Where the toolbar strip ends, to open windows below it so it stays in sight (a browser can't keep it on top): where
// fitStrip just put it, else where this window is while it is strip-sized; null when there's no strip.
let stripPlaced=null;
function stripBottom(){
  if(!SEPARATE()||!(STRIP||HOST))return null;
  if(stripPlaced&&Date.now()<stripPlaced.until)return stripPlaced.bottom;
  const f=outerFrame();return f.height<=200?f.y+f.height:null;
}
function belowStrip(place){
  const bottom=stripBottom(),here=thisScreen();
  if(bottom==null||place.top>=bottom+6||place.left>=here.availLeft+here.availWidth||place.left+place.width<=here.availLeft)return place;
  const top=bottom+6;
  return {...place,top,height:Math.max(240,Math.min(place.height,here.availTop+here.availHeight-top))};
}
// The toolbar's own window as the strip in Separate windows (moved to the top of its screen when the layout changes),
// or back to a size for the canvas in One window.
function fitStrip({move=false}={}){
  if(!STRIP)return;
  try{
    if(SEPARATE()){
      const chrome=Math.max(0,outerHeight-innerHeight);
      if(move){moveTo((screen.availLeft||0)+20,screen.availTop||0);stripPlaced={bottom:(screen.availTop||0)+Math.max(100,TOOLBAR_HEIGHT+chrome),until:Date.now()+5000};}
      clearTimeout(stripNarrowing);stripSizedFor=toolbarWords;resizeTo(stripWidth(),TOOLBAR_HEIGHT+chrome);
    }else{clearTimeout(stripNarrowing);stripSizedFor=0;resizeTo(Math.min(1280,screen.availWidth||1280),Math.min(860,screen.availHeight||800));}
  }catch{}
}
// An installed app's toolbar window left taller than its strip (a browser may refuse to size it without a click in it):
// a click on its empty area makes it the strip again (Alvin, 2026-12-02: "this window can reduce it's height and
// actually a window not toolbar").
if(STRIP&&!HOST)document.addEventListener('pointerdown',event=>{
  if(!SEPARATE()||innerHeight<=TOOLBAR_HEIGHT+40||event.target.closest?.('button,a,select,input,textarea,label,summary,details,dialog,[role=menu]'))return;
  if(document.querySelector('dialog[open],.retis-toolbar .arrange-panel,.retis-toolbar details[open],[data-window-menu-list]:not([hidden]),.retis-toolbar .terminal-command-panel,.universal-search,'+AI_CARDS))return;
  fitStrip();
},true);
// The toolbar strip grows while a dialog is open in it, and shrinks back after; so does the app's. An AI app's card
// ("<app> wants to control …", asking to spend points or to allow an action) grows it just enough to show the card under
// the toolbar's row: drawn in the middle of a strip, it was cut off (Hermes re-test, 2026-12-12).
const AI_CARDS='[data-ai-app-request],[data-ai-spend-request],[data-ai-action-request]';
if(STRIP||HOST&&!RETIS){
  new MutationObserver(()=>{
    if(!SEPARATE()){stripGrown=0;return;}
    // A dialog: room for it; a toolbar menu (Windows, Arrange, Recently closed, the window's name, Terminal commands
    // with the search list under them): down to the menu's last row.
    const menus=[...document.querySelectorAll('.retis-toolbar :is(.arrange-panel,[data-window-menu-list]:not([hidden]),details[open]>:not(summary),.terminal-command-panel),.universal-search')];
    const card=document.querySelector(AI_CARDS),row=Math.ceil(document.querySelector('.retis-toolbar')?.getBoundingClientRect().bottom||TOOLBAR_HEIGHT);
    // The card sits under the row, not in the middle of the strip (its style isn't watched, so this doesn't come back).
    // The Allow card is never taller than the strip can grow to: its words scroll, and Allow and Deny stay in view.
    if(card){card.style.top=row+12+'px';card.style.transform='translateX(-50%)';
      if(card.matches('[data-ai-app-request]'))card.style.maxHeight=Math.max(120,(screen.availHeight||800)-20-row-24)+'px';}
    const want=document.querySelector('dialog[open]')?Math.min(760,(screen.availHeight||800)-20)
      :card?Math.min((screen.availHeight||800)-20,Math.ceil(row+12+card.getBoundingClientRect().height+12))
      :menus.length?Math.min((screen.availHeight||800)-20,Math.ceil(Math.max(...menus.map(m=>m.getBoundingClientRect().bottom)))+12):0;
    if(WINDOWS_HOST)hostShape();
    if(want===stripGrown)return;stripGrown=want;
    if(HOST){HOST.toolbar(want?'grown':'on',want);return;}
    try{resizeTo(outerWidth,(want||TOOLBAR_HEIGHT)+Math.max(0,outerHeight-innerHeight));}catch{}
  }).observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['open','hidden']});
}
// The Windows app's toolbar window shows only what its page draws there, as the Mac app's see-through one does: the
// strip, and the menu, dialog or AI app's card open below it (CSS pixels from the page's top left).
let sentShape='';
function hostShape(){
  if(!WINDOWS_HOST||typeof HOST.shape!=='function')return;
  const parts=document.documentElement.hasAttribute('data-host-toolbar')
    ?[...document.querySelectorAll('.retis-toolbar,.retis-toolbar :is(.arrange-panel,[data-window-menu-list]:not([hidden]),details[open]>:not(summary),.terminal-command-panel),.universal-search,dialog[open],[data-ai-app-request],[data-ai-spend-request],[data-ai-action-request]')]:[];
  const rects=parts.map(node=>node.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0)
    .map(r=>[Math.floor(r.left),Math.floor(r.top),Math.ceil(r.width),Math.ceil(r.height)]);
  const text=JSON.stringify(rects);if(text===sentShape)return;sentShape=text;HOST.shape(rects);
}
// ── Separate windows: places and screens (P3, P4) ──────────────────────────────────────────────────────────────
// The screens the browser lets this page list (Chrome's "Manage windows on all your displays"). Asked when the
// person switches to Separate windows or picks Use all screens (decision 6), never on load; Safari has no list
// (decision 13), and then every window stays on the toolbar's screen.
async function loadScreens({ask=false}={}){
  if(RETIS)return null;
  if(HOST){screenList=(HOST.screens||[]).map(screenRecord);return screenList;}
  if(typeof getScreenDetails!=='function')return null;
  try{
    if(!ask){const state=(await navigator.permissions.query({name:'window-management'})).state;if(state!=='granted')return null;}
    if(!screenDetails){
      screenDetails=await getScreenDetails();
      screenDetails.addEventListener('screenschange',()=>{screenList=screenDetails.screens.map(screenRecord);render();});
      screenDetails.addEventListener('currentscreenchange',()=>render());
    }
    screenList=screenDetails.screens.map(screenRecord);
    return screenList;
  }catch{return null;}
}
const screenRecord=s=>({label:String(s.label||''),left:s.left,top:s.top,width:s.width,height:s.height,
  availLeft:s.availLeft??s.left,availTop:s.availTop??s.top,availWidth:s.availWidth??s.width,availHeight:s.availHeight??s.height,primary:!!s.isPrimary,scale:s.devicePixelRatio||1});
// The screen this page is on.
function thisScreen(){
  if(HOST?.screen)return screenRecord(HOST.screen);
  if(screenDetails?.currentScreen)return screenRecord(screenDetails.currentScreen);
  const s=globalThis.screen||{};
  return {label:'',left:s.left??s.availLeft??0,top:s.top??s.availTop??0,width:s.width||1280,height:s.height||800,
    availLeft:s.availLeft??0,availTop:s.availTop??0,availWidth:s.availWidth||s.width||1280,availHeight:s.availHeight||s.height||800,primary:true,scale:devicePixelRatio||1};
}
// The app says when screens come and go, as Chrome's screenschange does.
if(HOST&&!RETIS)HOST.on(event=>{if(event?.type==='screens'&&screenList){screenList=(event.screens||[]).map(screenRecord);render();}});
const sameScreen=(a,b)=>!!a&&!!b&&a.width===b.width&&a.height===b.height&&a.left===b.left&&a.top===b.top;
// The screen a window was saved on, among the screens there are now: same name and size, else same size and place in
// the arrangement, else same name, else main to main. Names can be empty or shared (P0), so they never decide alone.
function matchScreen(saved,list=screenList){
  if(!saved)return null;
  if(!list){const here=thisScreen();return sameScreen(here,saved)?here:null;}
  const tests=[s=>!!s.label&&s.label===saved.label&&s.width===saved.width&&s.height===saved.height,
    s=>s.width===saved.width&&s.height===saved.height&&s.left===saved.left&&s.top===saved.top,
    s=>!!s.label&&s.label===saved.label,
    s=>saved.primary===true&&s.primary];
  for(const test of tests){const found=list.find(test);if(found)return found;}
  return null;
}
// Where Browser b's window opens: its saved place on its screen, kept inside that screen; with that screen missing,
// the toolbar's screen at the same place relative to it, cascaded, and its saved place kept (Put back).
function placeFor(b,index,{width,height}){
  const p=b.placement,rect=p?.rect,saved=p?.screen,on=rect?matchScreen(saved):null;
  if(on&&rect){
    const w=Math.min(rect.width,on.availWidth),h=Math.min(rect.height,on.availHeight);
    return {left:on.availLeft+Math.min(Math.max(0,rect.x),on.availWidth-w),top:on.availTop+Math.min(Math.max(0,rect.y),on.availHeight-h),width:w,height:h};
  }
  const here=thisScreen(),step=28*(index%8);
  const w=Math.min(rect?.width||width,here.availWidth-40),h=Math.min(rect?.height||height,here.availHeight-60);
  if(rect&&saved){
    awayFrom.set(b.previewId,saved.label||'');
    const x=Math.min(Math.max(0,rect.x)+step,here.availWidth-w),y=Math.min(Math.max(0,rect.y)+step,here.availHeight-h);
    return {left:here.availLeft+Math.max(0,x),top:here.availTop+Math.max(0,y),width:w,height:h,away:true};
  }
  return {left:here.availLeft+80+step,top:here.availTop+80+step,width:w,height:h};
}
// A Retis Window moves itself to an absolute place (P0: a window may move itself). With `confirm` (an AI app's
// arrange), the promise gives {b, rect, at}: where the window says it is a moment after the move, or `at` null when it
// didn't answer in time. A browser may ignore a page's move without a word (Chrome can leave the window where it was,
// and the AI app would then be told it had moved).
const PLACE_ANSWER_MS=2500;
function placeRetisWindow(b,rect,{confirm=false}={}){
  const r={x:Math.round(rect.x),y:Math.round(rect.y),width:Math.round(rect.width),height:Math.round(rect.height)};
  expectPlace.delete(b.previewId);awayFrom.delete(b.previewId);
  if(!confirm){bus.send('place',{key:b.previewId,rect:r});return Promise.resolve(null);}
  const id=crypto.randomUUID();
  return new Promise(resolve=>{
    let stop=()=>{};
    const timer=setTimeout(()=>{stop();resolve({b,rect:r,at:null});},PLACE_ANSWER_MS);
    stop=bus.on('placed',message=>{
      if(message.id!==id)return;clearTimeout(timer);stop();
      const at=message.at;
      resolve({b,rect:r,at:at&&typeof at==='object'&&['x','y','width','height'].every(k=>Number.isFinite(at[k]))?at:null});
    });
    bus.send('place',{key:b.previewId,rect:r,id});
  });
}
// What a confirmed place did not do: 'move', 'resize', or 'unknown' when the window didn't say where it is. Its frame is
// the outer one the page moved, so only a title bar's height is allowed for, as where a window opened is (bus 'moved').
function placeNotDone({rect,at}){
  if(!at)return ['unknown'];
  const missed=[];
  if(Math.abs(at.x-rect.x)>8||Math.abs(at.y-rect.y)>48)missed.push('move');
  if(Math.abs(at.width-rect.width)>8||Math.abs(at.height-rect.height)>48)missed.push('resize');
  return missed;
}
// Tile on every screen: this workspace's open windows shared out over every screen, in order, each screen tiled.
function tileEveryScreen(options={}){
  const list=screenList?[...screenList].sort((a,b)=>a.left-b.left||a.top-b.top):null;
  const open=ui.browsers.filter(b=>retisOpen.has(b.previewId));
  if(!list||list.length<2||!open.length)return tileWindows(thisScreen(),open,options);
  const per=Math.ceil(open.length/list.length);
  return list.flatMap((s,i)=>tileWindows(s,open.slice(i*per,(i+1)*per),options));
}
// Gather here: every open window onto the toolbar's screen, cascaded.
function gatherWindows(options={}){
  const here=thisScreen();
  return ui.browsers.filter(b=>retisOpen.has(b.previewId)).map((b,i)=>{
    const w=Math.min(b.placement?.rect?.width||900,here.availWidth-80),h=Math.min(b.placement?.rect?.height||640,here.availHeight-100);
    return placeRetisWindow(b,{x:here.availLeft+40+28*(i%10),y:here.availTop+40+28*(i%10),width:w,height:h},options);
  });
}
// Windows placed away from a screen that was missing, now that it is back: one line with Put back.
function awayNote(){
  const back=[...awayFrom.keys()].map(key=>ui.browsers.find(b=>b.previewId===key)).filter(b=>b&&retisOpen.has(b.previewId)&&screenList&&matchScreen(b.placement?.screen));
  if(!back.length)return '';
  const name=back[0].placement.screen.label||t('another screen');
  return uiHTML`<p class="retis-away" role="status">${label('{0} windows from {1} are here.',String(back.length),name)} <button class="button" data-action="put-back">Put back</button></p>`;
}
function putBack(){
  for(const key of [...awayFrom.keys()]){
    const b=ui.browsers.find(x=>x.previewId===key),p=b?.placement,on=p?.rect?matchScreen(p.screen):null;
    if(b&&on)placeRetisWindow(b,{x:on.availLeft+p.rect.x,y:on.availTop+p.rect.y,width:Math.min(p.rect.width,on.availWidth),height:Math.min(p.rect.height,on.availHeight)});
  }
}
// A Phema the person closed (its × on the canvas or in the toolbar, its window's Close or ×): out of the workspace, first
// in Recently closed with its parameters, so whatever it kept in its window reopens with it.
function closeToRecent(b){
  const w=currentWorkspace(),index=ui.browsers.indexOf(b);if(index<0)return;
  rememberOwnPlace(b);
  captureWorkspace();
  const snapshot=workspaceSnapshot(w).browsers[index];
  // Its name as its window showed it: the page's own words first (agent pages carry their names), then the Terminal's (#1090).
  recentClosed.add({snapshot,title:resolveUIMessage([uiBundle(b.customLayout)],b.uiLanguage||currentLocale(),String(b.design?.title||'Browser'),(_locale,key)=>t(key)),ticker:b.ticker||''});
  ui.browsers=ui.browsers.filter(x=>x!==b);if(ui.activeId===b.id)ui.activeId=ui.browsers[0]?.id;if(!ui.browsers.length)ui.focus=false;
  retisRemote.delete(b.previewId);retisHandles.delete(b.previewId);persist();
}
// The entries of Recently closed, newest first: each reopens its Phema.
function recentClosedItems(){
  return recentClosed.items.map(item=>uiHTML`<button role="menuitem" data-action="reopen-closed" data-closed="${esc(item.id)}">${label(item.title)}${item.ticker?' · '+esc(item.ticker):''}</button>`).join('');
}
// Reopen a Phema from Recently closed as it was: in its own window where it was, or on the canvas. It leaves the list
// once it is open again; one that can no longer open leaves it too.
async function reopenClosed(id){
  const shown=recentClosed.items.find(item=>item.id===id);if(!shown)return;
  if(ui.browsers.length>=12){toast(t('Close a browser before opening another.'));return;}
  let taken;
  try{taken=await recentClosed.take(id);}
  catch(error){
    if(error?.status!==404){toast(t('{0} could not reopen: {1}',shown.title||'Browser',String(error?.message||error)));return;}
    taken=null;
  }
  const next=taken&&normalizedBrowser(taken.snapshot);
  if(!next){await recentClosed.remove(id);render();return;}
  const b=workspaceFromSaved({id:ui.workspaceId,name:'',browsers:[next],activeIndex:0}).browsers[0];
  b.previewId=taken.snapshot.previewId||crypto.randomUUID();
  if(SEPARATE()||b.placement?.open===true)b.openWindow=true;
  ui.browsers.push(b);ui.activeId=b.id;render();
  await persist();
  await recentClosed.remove(id);render();
}
// The layout map: the screens and this workspace's windows on them, scaled into width × height. Shown in the toolbar
// when it has the room, and the picture Workspace history keeps with each version in Separate windows.
function layoutMapHTML(width,height,cls,id=''){
  const screens=screenList?.length?screenList:[thisScreen()];
  const windows=ui.browsers.map(b=>{const p=b.placement,on=p?.rect?matchScreen(p.screen):null;
    return on?{b,x:on.availLeft+p.rect.x,y:on.availTop+p.rect.y,w:p.rect.width,h:p.rect.height,open:retisOpen.has(b.previewId)}:null;}).filter(Boolean);
  const left=Math.min(...screens.map(s=>s.left)),top=Math.min(...screens.map(s=>s.top));
  const right=Math.max(...screens.map(s=>s.left+s.width)),bottom=Math.max(...screens.map(s=>s.top+s.height));
  const pad=8,scale=Math.min((width-2*pad)/Math.max(1,right-left),(height-2*pad)/Math.max(1,bottom-top));
  const box=(x,y,w,h)=>`left:${Math.round(pad+(x-left)*scale)}px;top:${Math.round(pad+(y-top)*scale)}px;width:${Math.max(2,Math.round(w*scale))}px;height:${Math.max(2,Math.round(h*scale))}px`;
  const style=id?` data-picture-style="${esc(JSON.stringify({position:'relative',left:'0px',top:'0px'}))}"`:'';
  return `<div class="${esc(cls)}"${id?` id="${esc(id)}"`:''}${style} style="width:${width}px;height:${height}px" aria-hidden="true">`+
    screens.map(s=>`<div class="retis-map-screen" style="${box(s.left,s.top,s.width,s.height)}"><span>${esc(s.label||'')}</span></div>`).join('')+
    windows.map(({b,x,y,w,h,open})=>`<div class="retis-map-window ${open?'is-open':'is-closed'}" style="${box(x,y,w,h)}"><span>${esc(String(b.design?.title||''))}${b.ticker?' · '+esc(b.ticker):''}</span></div>`).join('')+
    `</div>`;
}
// The map in the toolbar after a window moved, without drawing the whole toolbar again.
function refreshMap(){
  const map=document.querySelector('.retis-toolbar-body .retis-map');if(map)map.outerHTML=layoutMapHTML(640,240,'retis-map');
  const picture=document.getElementById('retis-map-picture');if(picture)picture.outerHTML=layoutMapHTML(480,300,'retis-map retis-map-picture','retis-map-picture');
}

// The Layout setting (Settings → 終端視窗). Not on a phone.
function layoutSettingsHTML(){
  if(PHONE)return '';
  const mode=layoutMode();
  return uiHTML`<fieldset class="layout-setting" data-layout-setting><legend>Layout</legend><label><input type="radio" name="layoutMode" value="single" ${mode==='single'?'checked':''}> One window</label><label><input type="radio" name="layoutMode" value="separate" ${mode==='separate'?'checked':''}> Separate windows</label><p class="setting-note">Separate windows: a small Retis Terminal toolbar, and each Phema in a window of its own.</p></fieldset>`;
}
document.addEventListener('change',event=>{
  if(event.target.name!=='layoutMode'||!event.target.closest('[data-layout-setting]'))return;
  setLayout(event.target.value).catch(error=>toast(error.message));
});
async function setLayout(mode){
  const saved=await api('/api/settings',{method:'PUT',body:{layoutMode:mode}});
  runtime.settings.preferences={...runtime.settings.preferences,layoutMode:saved?.layoutMode||mode};
  if(RETIS){bus.send('settings-saved',{key:retisKey});return;}
  applyLayout();
  // Then the screens, so windows can be placed on every screen (decision 6); the windows opened from the click first.
  if(SEPARATE()){await loadScreens({ask:true});render();}
}
// Into Separate windows, each Browser opens in a window of its own where it sat on the canvas; back into One window,
// the Retis Windows close and their Browsers are on the canvas again, at their places.
function applyLayout(){
  if(RETIS)return;
  if(SEPARATE()){
    const canvas=$('.window-canvas')?.getBoundingClientRect(),outer=outerFrame(),chrome=Math.max(0,outer.height-innerHeight);
    for(const b of ui.browsers){
      dockTabs(b);b.placement={open:true};
      if(retisOpen.has(b.previewId))continue;
      b.openWindow=true;
      if(canvas&&b.frame)b.openAt={left:outer.x+canvas.left+b.frame.x,top:outer.y+chrome+canvas.top+b.frame.y};
    }
    ui.focus=false;closeModal();
    fitStrip({move:true});render();persist();return;
  }else{
    for(const b of ui.browsers){if(retisOpen.has(b.previewId)){closingByUs.add(b.previewId);takeBack(b);}b.placement=null;}
    retisOpen=new Set();retisHandles.clear();closeModal();
    // The toolbar strip becomes the one Terminal window again, at a size for its canvas.
    fitStrip();
  }
  render();persist();
}
// A setting saved in a Retis Window: this page reads it, applies it, and the other windows draw again.
async function settingsSavedIn(key){
  const before=layoutMode();
  settingsOrigin={key,until:Date.now()+3000};
  runtime.settings=await api('/api/settings');
  applyAccountTheme();
  const language=runtime.settings.preferences?.uiLanguage;if(validLocale(language))setLocale(language,{persist:false});
  window.dispatchEvent(new Event('focus'));  // display time zone, format and market colours (connected.js)
  applySessionName();
  if(layoutMode()!==before)applyLayout();else render();
}

function panelHeader(p, extra='') { return uiHTML`<div class="panel-heading"><h3>${label(p.title)}</h3>${extra}</div>`; }

function renderRequirements(def) {
  return uiHTML`<div class="requirements-inline"><div class="requirements-caption">Requested by App Consultant <span>Source independent</span></div>${def.requirements.map(r=>uiHTML`<div class="requirement-line"><span>${icon('check')} ${label(r.label)}</span><small>${r.mode==='stream'?'Stream capable':'Snapshot'} · ${r.essential?'Required':'Optional'}</small></div>`).join('')}<p>Requirements are resolved against registered sources. Missing requirements remain visible.</p></div>`;
}




// One search over every Phema storage; one that does not answer gets a note while the others' Phemas still open.
function requestWorkspaceSearch(command='',target='new',current=null){closeModal();previews.capture(true).catch(()=>{});
 try{
  const dialog=phemaSelector.open({target,current});
  // A new Retis Window that has no Phema yet is its chooser: the chooser fills it, with no frame around it.
  if(CHOOSE&&!ui.browsers.length)dialog?.classList?.add('fills-window');
  return dialog;
 }catch(error){toast(error.message);}}
// The open layout's Phema and its current parameter values, so Change layout starts from them.
function currentLayout(b){
 const entry=b?.customLayout;if(!entry?.id)return null;
 return {phemaId:entry.id,key:b.selectionKey||null,parameters:Object.fromEntries(Object.entries(entry.design?.params||{}).filter(([,s])=>s&&typeof s==='object'&&'default' in s).map(([key,s])=>[key,structuredClone(s.default)]))};
}






function tickerOnly(command) {
  return /^\^?[A-Za-z0-9]{1,12}(?:[.-][A-Za-z0-9]+)*(?:=[A-Za-z]+)?$/.test(command.trim()) && !/^(HELP|MARKETS?|WATCHLIST|PORTFOLIO|COMPARE|REVIEW|MAIN|EVENT|EARNINGS|NEWS|CHART|PRICE|PRICES|RESEARCH|REPORTS)$/i.test(command.trim());
}

// A window that isn't signed in can't load layouts: its New Data Browser buttons look unavailable
// and say why, and pressing one opens Plaza account, where the window signs in, with the same sentence on top.
const SIGN_IN_FIRST='Sign in first to open a Data Browser.';
function newBrowserState(){return runtime.user?'':'aria-disabled="true" '+attribute('title',SIGN_IN_FIRST);}
function signInFirst(){if(ui.modal)closeModal();ui.signInFirst=true;ui.settingsTab='plaza';openModal('settings');}
function openModal(type, id) {
  if(type==='consultant'){if(id)ui.activeId=id;return requestWorkspaceSearch('',id?'current':'new',id?currentLayout(active()):null);}
  closePlazaStatus();
  closeTerminalCommands();
  lastFocus = document.activeElement;
  // Another dialog in place of Workspaces stops its role workspaces read (only then: a dialog may open while this
  // module still starts, before that read's state exists).
  const fromWorkspaces=ui.modal==='workspaces'&&type!=='workspaces';
  ui.modal = type;
  if (id) ui.activeId=id;
  
  renderModal();
  if(type==='workspaces')loadRoleWorkspaces();else if(fromWorkspaces)stopRoleWorkspaces();
}
function closeModal() {
  // The Settings window is its Settings: closing them closes the window.
  if(PANEL&&ui.modal==='settings'){window.close();return;}
  const wasWorkspace=ui.modal==='workspaces';
  if(wasWorkspace)stopRoleWorkspaces();
  ui.modal=null; ui.signInFirst=false; $('#overlay').innerHTML='';
  if(lastFocus?.isConnected) lastFocus.focus();
  else $(wasWorkspace?'.workspace-toggle':'.terminal-command-toggle')?.focus();
}
function dialogFrame(title, body, wide = false) {
  return uiHTML`<dialog class="modal ${wide?'wide-modal':''} ${ui.modal==='workspaces'?'workspace-modal':''} ${ui.modal==='consultant'?'consultant-modal':''}" ${attribute("aria-label",title)}><div class="modal-top"><span>${icon(ui.modal==='settings'?'settings':ui.modal==='workspaces'?'layers':'sparkle')} ${label(title)}</span><button class="icon-button" data-action="dismiss" aria-label="Close dialog">${icon('close')}</button></div>${body}</dialog>`;
}
function renderWorkspaceManager() {
  const current=currentWorkspace();
  return uiHTML`<div class="workspace-manager"><p class="workspace-intro">Workspaces follow your Plaza account.</p>
    <section class="workspace-current" aria-label="Current workspace"><h3>Current workspace</h3><form id="workspace-rename-form" class="workspace-name-form"><label for="workspace-name">Workspace name</label><input id="workspace-name" name="name" aria-label="Workspace name" value="${esc(workspaceName(current))}" maxlength="60" required autocomplete="off"/><button class="button subtle" type="submit">Rename workspace</button></form><div class="workspace-save-row"><span class="workspace-storage-status">${icon(ui.storageError?'clock':'check')} ${label(ui.storageError?'Not saved · session only':'Saved to your account')}</span><button class="button subtle" data-action="save-current-workspace" aria-label="Save current workspace">${icon('save')} Save current workspace</button></div></section>
    ${ui.storageError?uiHTML`<p class="workspace-error" role="alert">${label(ui.storageError)}</p>`:''}
    <div class="workspace-save-row">${SEPARATE()?'':uiHTML`<button class="button" data-action="tile">Tile all browsers</button>`}<button class="button" data-workspace-action="saved-library">Load saved workspace</button><button class="button" data-workspace-action="export">Export workspace</button><button type="button" class="button" data-workspace-action="import">Import workspace</button><input type="file" accept="application/json,.json" data-workspace-import hidden>${readWorkspaceStore(localStorage).data?uiHTML`<button class="button" data-workspace-action="legacy">Import legacy workspaces</button>`:''}<button class="button" data-workspace-action="conflicts">Review saved drafts</button><button class="button" data-workspace-action="history">Workspace history</button><button class="button" data-workspace-action="duplicate">Duplicate current</button><button class="button" data-workspace-action="delete">Delete current</button></div><div class="section-label">WORKSPACES <span>${ui.workspaces.length}</span></div><div class="workspace-list" aria-label="Saved workspaces">${ui.workspaces.map(w=>uiHTML`<div class="workspace-entry ${w.id===ui.workspaceId?'is-current':''}" data-workspace-id="${esc(w.id)}"><button class="workspace-load" data-action="load-workspace" data-workspace-id="${esc(w.id)}" aria-label="Load workspace ${esc(workspaceName(w))}" ${w.id===ui.workspaceId?'disabled':''}>${icon('grid')}<span class="workspace-entry-text"><strong title="${esc(workspaceName(w))}">${esc(workspaceName(w))}</strong><small>${w.browsers.length===1?label('1 browser'):label('{0} browsers',w.browsers.length)} · ${ui.storageError?label('Open in this session'):w.updatedAt?label('Saved {0}',displayDateTime(w.updatedAt)):label('Saved to your account')}</small></span>${w.id===ui.workspaceId?uiHTML`<span class="workspace-active-label">Current</span>`:icon('arrow')}</button></div>`).join('')}</div>
    <section id="role-workspaces" class="role-workspaces" aria-label="Role workspaces">${roleWorkspacesHTML()}</section>
    <form id="workspace-create-form" class="workspace-create-form"><label for="new-workspace-name">New workspace</label><input id="new-workspace-name" name="name" aria-label="New workspace name" placeholder="Workspace name, e.g. My watchlist" maxlength="60" required autocomplete="off"/><button class="button primary" type="submit">${icon('plus')} Create workspace</button></form></div>`;
}
function renderModal() {
  if (!ui.modal) return;
  let html='';
  if(ui.modal==='workspaces') {
    html=dialogFrame('Workspaces',renderWorkspaceManager());
  } else if(ui.modal==='settings') {
    html=settingsDialogHTML();
  } else if(ui.modal==='help') {
    html=dialogFrame('Command reference',commandReferenceHTML());
  } else if(ui.modal==='dbl') {
    html=dialogFrame('Layout definition',uiHTML`<div class="settings-body"><p>View content in its owning agent workspace.</p></div>`);
  } else if(ui.modal==='discussion') {
    const b=active();
    html=dialogFrame('Pulse chat',discussionHTML(b,ui.discussionNodeId));

  }
  const existing=$('#overlay .consultant-modal');
  // Settings drawing again as its parts load (connected:settings) keeps its dialog, and the dropdown or field in use.
  const shown=ui.modal==='settings'&&$('#overlay dialog[data-modal="settings"]');
  if(shown){redrawKeepingFocus(shown,parseDialog(html),()=>ui.modal==='settings'?parseDialog(settingsDialogHTML()):null);return;}
  $('#overlay').innerHTML=html;
  const dialog=$('#overlay dialog');
  if(ui.modal==='settings')dialog.dataset.modal='settings';
  if(ui.modal==='discussion'){dialog.dataset.uiLocale=active()?.uiLanguage||'';applyUI(dialog);}
  dialog.showModal();
  
  dialog.addEventListener('cancel', e=>{e.preventDefault();closeModal()});
  // Only a click whose press and release are both outside closes it, not a text selection dragged out (#152).
  closeOnOutsideClick(dialog,closeModal);
}

function settingsDialogHTML() {
  return dialogFrame('Terminal settings',uiHTML`<div class="settings-body terminal-settings"><div class="settings-tabs" role="tablist" aria-label="Terminal settings">${['workspace','sources','connections','runs','ai','plaza'].map(t=>uiHTML`<button type="button" role="tab" id="settings-tab-${t}" aria-controls="settings-panel-${t}" aria-selected="${ui.settingsTab===t}" tabindex="${ui.settingsTab===t?'0':'-1'}" class="${ui.settingsTab===t?'selected':''}" data-action="settings-tab" data-tab="${t}">${label(t==='plaza'?'Plaza account':t==='sources'?'Data sources':t==='runs'?'Scheduled runs':t==='ai'?'AI apps':t==='workspace'?'Terminal window':t[0].toUpperCase()+t.slice(1))}</button>`).join('')}</div>${settingsContent()}</div>`);
}
const parseDialog=html=>{const template=document.createElement('template');template.innerHTML=html;return template.content.firstElementChild;};
function settingsContent() {
  return ['workspace','sources','connections','runs','ai','plaza'].map(tab=>uiHTML`<div class="settings-panel" id="settings-panel-${tab}" role="tabpanel" aria-labelledby="settings-tab-${tab}" ${ui.settingsTab===tab?'':'hidden'}>${tab==='plaza'&&ui.signInFirst?uiHTML`<p class="signin-first-note" role="alert">Sign in first to open a Data Browser.</p>`:''}${tab==='workspace'?(runtime.permissions?.canConfigure===true?sessionNameSettingsHTML():'')+`<div class="window-actions">${windowActionsHTML()}</div>`+layoutSettingsHTML()+renderThemeSettings():''}${settingsHTML(tab)}</div>`).join('');
}
function selectSettingsTab(tab) {
  if(!['workspace','sources','connections','runs','ai','plaza'].includes(tab))return;
  ui.settingsTab=tab;
  document.querySelectorAll('[data-action="settings-tab"]').forEach(button=>{
    const selected=button.dataset.tab===tab;
    button.classList.toggle('selected',selected);
    button.setAttribute('aria-selected',String(selected));
    button.tabIndex=selected?0:-1;
    document.getElementById(button.getAttribute('aria-controls')).hidden=!selected;
  });
  document.getElementById('settings-tab-'+tab)?.focus({preventScroll:true});
}

// Universal search (universal-search.js; LSEG Workspace gaps 1-4, Alvin 2026-12-08): the command bar finds pages,
// instruments, agents, workspaces, recent items and actions, each from its owner. Enter with nothing chosen opens the
// agent workspaces launcher, as the bar did before.
// Command bar actions an AI app's search never opens: signing in to Plaza and sending feedback stay the person's.
const AI_REFUSED_ACTIONS=new Set(['plaza','send-feedback']);
// What the command bar offers to run; the Command reference lists the same (#727).
const SEARCH_ACTIONS=[{id:'new',title:'New Data Browser',keywords:['open','phema']},{id:'workspaces',title:'Workspaces'},{id:'settings',title:'Terminal settings',keywords:['preferences']},
  {id:'plaza',title:'Plaza account',keywords:['sign in','points']},{id:'agent-workspaces',title:'Agent workspaces'},{id:'save-current-workspace',title:'Save current workspace'},
  {id:'send-feedback',title:'Send feedback'}];
const universalSearch=installUniversalSearch({request:api,text:t,notice:toast,
 workspaces:()=>ui.workspaces.map(w=>({id:w.id,name:workspaceName(w),current:w.id===ui.workspaceId,windows:(w.id===ui.workspaceId?ui.browsers:w.browsers).length})),
 actions:()=>SEARCH_ACTIONS.map(action=>({...action})),
 // A row names the owner that answered it (`from`), so only that library is asked and the step shows while it waits (#331).
 openPage:async({key,parameters={},from=null,name=''})=>{const at=String(key||'').indexOf(':'),clear=openingIndicator(t,'Opening Phema…');
  try{if(!await phemaSelector.openByKey({key:key.slice(at+1),prefixes:[key.slice(0,at+1)],parameters,owner:from,name,onStep:clear.say,options:{arrange:false}}))throw new Error(t('That page is no longer in its library; search again.'));}finally{clear();}},
 // An agent opens its own workspace entry, with the seconds while it opens; with none, why (#716).
 openAgent:({id,name})=>workspaceLauncher.openPreferred({name,agent:id,resolve:(entry,say)=>{say?.('Opening {0}…',entry.name);
  return resolveWorkspaceEntry({entry,request:api,toEntry:phemaToEntry,workspaceId:currentWorkspace().id,text:t});}}),
 fallback:query=>workspaceLauncher.open({query}),after:()=>closeTerminalCommands()});
function runCommand(command){return universalSearch.submit(String(command||'').trim());}

document.addEventListener('submit',e=>{
  if(e.target.id==='workspace-create-form' || e.target.id==='workspace-rename-form') {e.preventDefault();submitWorkspaceName(e.target,e.target.id==='workspace-create-form');return;}
  if(e.target.id==='command-form') {e.preventDefault();runCommand(new FormData(e.target).get('command'));}
  if(e.target.matches('.browser-command-form')) {e.preventDefault();runCommand(new FormData(e.target).get('command'),e.target.dataset.browserId,true);}
  
});
document.addEventListener('input',e=>{
  if(e.target.closest('#workspace-create-form,#workspace-rename-form'))e.target.setCustomValidity('');
  if(e.target.id==='command')ui.terminalDraft=e.target.value;
  const form=e.target.closest('.browser-command-form');
  if(form && e.target.name==='command'){
    const b=ui.browsers.find(item=>item.id===form.dataset.browserId);
    if(b)b.commandDraft=e.target.value;
  }
});
document.addEventListener('change',e=>{
  if(e.target.id==='open-target')ui.target=e.target.value;
  if(e.target.id==='density'){ui.density=e.target.value;render();}
});
document.addEventListener('keydown',e=>{
  if(e.target.matches('[data-action="settings-tab"]')&&['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){
    e.preventDefault();
    const tabs=['workspace','sources','connections','runs','ai','plaza'],index=tabs.indexOf(ui.settingsTab);
    selectSettingsTab(tabs[e.key==='Home'?0:e.key==='End'?2:(index+(e.key==='ArrowRight'?1:2))%3]);
    return;
  }
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(ui.modal)closeModal();openTerminalCommands();}
  if(e.key==='Escape'&&!ui.modal){
    if(ui.terminalCommandOpen){e.preventDefault();closeTerminalCommands(true);return;}
    if(ui.topMoreOpen){e.preventDefault();closeTopMore(true);return;}
    const form=e.target.closest('.browser-command-form');
    if(form){const b=ui.browsers.find(item=>item.id===form.dataset.browserId);if(b){e.preventDefault();toggleBrowserCommand(b,false);}}
  }
  if((e.key==='Enter'||e.key===' ')&&e.target.matches('tr[data-action]')){e.preventDefault();e.target.click();}
});
document.addEventListener('click',async e=>{
  if(ui.terminalCommandOpen&&!e.target.closest('.terminal-command-menu'))closeTerminalCommands();
  // Any click but its own button closes the More menu; a chosen item still does what it does.
  if(ui.topMoreOpen&&!e.target.closest('.top-more-toggle'))closeTopMore();
  const el=e.target.closest('[data-action]');if(!el)return;
  const action=el.dataset.action, id=el.dataset.id, b=ui.browsers.find(x=>x.id===id);
  if(SEPARATE()&&separateAction(action,b,el))return;
  // Recently closed: its list in the sidebar (One window; the toolbar has its own menu), and reopening one entry.
  if(action==='reopen-closed'){ui.recentOpen=false;reopenClosed(el.dataset.closed);return;}
  if(action==='recent-menu'){
    ui.recentOpen=!ui.recentOpen;
    // A collapsed sidebar opens, so the list has room.
    if(ui.recentOpen&&sidebarIsCollapsed()){if(narrowViewport.matches)narrowSidebarOpen=true;else ui.sidebarCollapsed=false;}
    render();return;
  }
  if(action==='pop-out'&&b){popOut(b);return;}
  if(action==='pop-out-tab'&&b){popOutTab(b,el.dataset.tab);return;}
  if(action==='show-tab-window'&&b){showTabWindow(b,el.dataset.tab);return;}
  if(action==='dock-tab'&&b){dockTab(b,el.dataset.tab);return;}
  if(action==='show-own-window'&&b){if(ui.windowsOpen){ui.windowsOpen=false;render();}showOwnWindow(b);return;}
  if(action==='bring-back'&&b){if(RETIS){bus.send('bring-back',{key:retisKey});return;}bringBack(b);return;}
  if(action==='close'&&RETIS){
    // What its views keep in this window first, which closing takes (Close or Cancel), then its unsaved work: Save,
    // Don't Save or Cancel (unsaved-prompt.js). The Terminal page then keeps it in Recently closed.
    if(!await confirmRemove(unsavedWork.kept({within:document.body})))return;
    if(!await confirmClose(unsavedWork.local({within:document.body}),ids=>unsavedWork.save(ids)))return;
    bus.send('close-phema',{key:retisKey});closeRetis();return;
  }
  if(action==='terminal-command'){if(ui.terminalCommandOpen)closeTerminalCommands(true);else openTerminalCommands();return;}
  if(action==='top-more'){if(ui.topMoreOpen){closeTopMore(true);return;}closePlazaStatus();ui.topMoreOpen=true;render();$('#top-more-menu [role="menuitem"]')?.focus();return;}
  if(action==='close-terminal-command'){closeTerminalCommands(true);return;}
  if(action==='reload-phema'&&b){
   el.disabled=true;el.setAttribute('aria-busy','true');
   try{await refreshPhemaFrame(document,b,{read:target=>reloadBrowserPhema(target,{readLayout:()=>refreshSavedLayouts([target],api)}),render:renderBrowserPanels,
    mounted:async(target,node)=>{node.dataset.phemaUi=JSON.stringify(uiBundle(target.customLayout)||{});
     const title=node.querySelector('.browser-title-line strong');if(title)title.innerHTML=label(target.design.title);
     const nav=document.querySelector('.browser-nav-item[data-id="'+CSS.escape(target.id)+'"] strong');if(nav)nav.innerHTML=label(target.design.title);
     const tab=document.querySelector('.window-tabs [data-id="'+CSS.escape(target.id)+'"]');if(tab)for(const text of tab.childNodes)if(text.nodeType===3&&text.textContent.trim())text.textContent=target.design.title;
     const layout=node.querySelector('.browser-layout');layout.style.cssText=browserLayoutStyle(target);
     layout.className='browser-layout layout-'+layoutKind(target.layoutId)+(target.design.layout.columns===12?' composed-browser-layout':'')+(usesFreePlacement(target.design.layout)?' free-placement':'');
     mountPhemaEdit(node,target);applyUI(node);await persist();}});}
   // The reason comes as an English key (phema-frame-refresh.mjs); it shows in the window's language.
   catch(error){toast(t(error.message));}finally{el.disabled=false;el.removeAttribute('aria-busy');}return;
  }
  if(action==='browser-language'){if(b)openBrowserLanguageDialog({value:b.uiLanguage,onChange:async value=>{await setBrowserLanguage(b,value);const node=document.querySelector('[data-browser="'+b.id+'"]');node.dataset.uiLocale=value||'';applyUI(node);await persist();}});return;}
  if(action==='review-layout-update'&&b?.layoutConflict){
    const conflict=b.layoutConflict,dialog=document.createElement('dialog');dialog.className='config-dialog';
    dialog.innerHTML=uiHTML`<div class="config-dialog-header"><h2>Review layout update</h2></div><div class="config-dialog-body"><p>The new layout changes mapped datasets. Keep this revision or open the update in a separate Browser with fresh mappings.</p><p>${esc(conflict.requirements.join(', '))}</p><button data-view>View Content</button><pre hidden></pre></div><footer class="config-dialog-footer"><button data-keep>Keep current revision</button><button data-open>Open updated copy</button></footer>`;
    document.body.append(dialog);dialog.onclose=()=>dialog.remove();dialog.querySelector('[data-keep]').onclick=()=>dialog.close();dialog.querySelector('[data-view]').onclick=()=>{const pre=dialog.querySelector('pre');pre.textContent=JSON.stringify(conflict.entry,null,2);pre.hidden=false;};
    dialog.querySelector('[data-open]').onclick=()=>{if(ui.browsers.length>=12){toast(t('Close a browser before opening another. The preview supports 12.'));return;}const copy=createBrowser(b.command,conflict.entry);copy.consultantId=conflict.agentId;copy.layoutPublication={publicationId:conflict.publicationId,revision:conflict.revision};ui.browsers.push(copy);ui.activeId=copy.id;dialog.close();render();};dialog.showModal();return;
  }
  if(action==='browser-edit'){if(b)togglePhemaEdit(b);return;}
  // The link-group chip: next colour, then not linked. A Browser joining a group takes its latest values.
  if(action==='link-group'){if(b)joinGroup(b,nextGroup(b.linkGroup));return;}
  if(action==='browser-command'){if(b)toggleBrowserCommand(b);return;}
  if(el.closest('.terminal-command-actions'))closeTerminalCommands();
  if(action==='toggle-sidebar'){if(narrowViewport.matches)narrowSidebarOpen=!narrowSidebarOpen;else ui.sidebarCollapsed=!ui.sidebarCollapsed;render();$('.sidebar-toggle')?.focus();return;}
  if(action==='agent-workspaces'){closeModal();workspaceLauncher.open();return;}
  if(action==='starter-retry'){ui.starterFailure=null;starterPending=true;render();openStarterWorkspace();return;}
  if(action==='new'||action==='library'){if(!runtime.user){signInFirst();return;}openModal('consultant');return;}
  if(action==='workspaces'){await persist();openModal('workspaces');return;}
  if(action==='open-role-workspace'){const found=roleWorkspaces.items.find(item=>item.key===el.dataset.templateKey);if(found)openTemplateWorkspace(found);return;}
  if(action==='reload-role-workspaces'){loadRoleWorkspaces({force:true});return;}
  if(action==='load-workspace'){loadWorkspace(el.dataset.workspaceId);return;}
  if(action==='save-current-workspace'){
    previews.capture(true).catch(()=>{});
    const saved=await persist();
    renderModal();
    $('[data-action="save-current-workspace"]')?.focus();
    toast(saved?t('{0} saved to your account.',currentWorkspace().name):ui.storageError);
    return;
  }
  if(action==='settings'||action==='plaza'){ui.settingsTab=action==='plaza'?'plaza':'workspace';openModal('settings');return;}
  if(action==='help'){openModal('help');return;}
  if(action==='guide'){openGuide();return;}
  if(action==='send-feedback'){if(!runtime.user){signInFirst();return;}openFeedbackDialog({request:api,facts:feedbackFacts(),account:runtime.user.email||''});return;}
  
  
  if(action==='dismiss'){closeModal();return;}
  if(action==='workspace'){ui.focus=false;rememberMaximized();render();return;}
  if(action==='activate'){bringToFront(id);if(ui.focus)layoutWindows();else if(el.closest('.browser-nav,.window-tabs'))$(`[data-browser="${id}"]`)?.scrollIntoView({block:'nearest'});return;}
  if(action==='save'){const ok=await persist();toast(ok?t('Workspace saved to your account.'):ui.storageError);if(ok)previews.capture(true).catch(()=>{});return;}
  if(action==='tile'||action==='focus'){ui.focus=action==='focus';if(action==='tile')ui.arrange=true;rememberMaximized();if(ui.modal==='workspaces')closeModal();render();return;}
  if(action==='maximize'){ui.activeId=id;ui.focus=!ui.focus;rememberMaximized();render();return;}
  // Close (its × on the canvas, or in the toolbar's list in Separate windows): first what its views keep in their window,
  // which the close takes (Close or Cancel), then its unsaved work; then it goes to Recently closed.
  if(action==='close'&&b){
    // A page open in Phema Edit asks first (#1048): a × aimed at the page's own dialogs took the page away.
    if(b.editMode&&!await confirmEditing(windowName(b)))return;
    if(!await confirmRemove(browserKeeps(b)))return;
    if(!await confirmClose(browserUnsaved(b),ids=>unsavedWork.save(ids,{saveRemote:saveInWindow})))return;
    if(ui.browsers.includes(b)){closeToRecent(b);render();}
    return;
  }
  if(action==='close'){ui.browsers=ui.browsers.filter(x=>x.id!==id);if(ui.activeId===id)ui.activeId=ui.browsers[0]?.id;if(!ui.browsers.length)ui.focus=false;render();return;}
  if(action==='history'){
   // The current version and each kept version with its picture (workspace-history.js).
   try{await openWorkspaceHistory({api,persist,storage:scopedStorage()});}catch(error){toast(error.message);}return;
  }
 if(action==='duplicate'){if(ui.browsers.length>=12){toast(t('This Terminal supports up to 12 browsers.'));return;}const copy=createBrowser(b.command,b.customLayout);copy.range=b.range;copy.uiLanguage=b.uiLanguage;copy.fieldBindings=normalizeFieldBindings(b.fieldBindings);copy.refreshOverrides=normalizeRefreshOverrides(b.refreshOverrides);copy.contentOverrides=normalizeContentOverrides(b.contentOverrides);copy.instrumentOverrides=normalizeInstrumentOverrides(b.instrumentOverrides);copy.parameterValues=normalizeResearchState(b.parameterValues);copy.researchView=normalizeResearchState(b.researchView);copy.layoutPublication=b.layoutPublication?{...b.layoutPublication}:undefined;copy.consultantId=b.consultantId;copy.frame={...b.frame,x:b.frame.x+28,y:b.frame.y+28};ui.browsers.push(copy);if(SEPARATE())copy.openWindow=true;ui.activeId=copy.id;ui.focus=false;render();toast(t('Independent browser copy opened.'));return;}
  if(action==='change-layout'){openModal('consultant',id);ui.target='current';renderModal();return;}
  if(action==='range'){b.range=el.dataset.range;render();return;}
  if(action==='requirements'){b.showRequirements=!b.showRequirements;render();return;}
  if(action==='select-ticker'){workspaceLauncher.open({query:String(el.dataset.ticker||'')});return;}
  if(action==='ticker-research'){runCommand(`${el.dataset.ticker} RESEARCH`);return;}
  
  
  if(action==='inspect-dbl'){ui.modal='dbl';renderModal();return;}
  
  
  if(action==='settings-tab'){selectSettingsTab(el.dataset.tab);return;}
  if(action==='run-example'){closeModal();runCommand(el.dataset.command);return;}
  if(action==='discussion'){ui.discussionNodeId=el.dataset.nodeId;openModal('discussion',id);return;}
});


// Phemas on this Terminal working together: link groups and the list of open Phemas (link-groups.js).
installNotices({api,signedIn:()=>!!runtime.user,show:message=>toast(message,{keep:false})});
installViewIntros({api,signedIn:()=>!!runtime.user});
installWindowSave({api,remoteIdOf,browser:id=>ui.browsers.find(b=>b.id===id),notice:message=>toast(message),show:message=>toast(message,{keep:false})});
installLinkGroups({account:()=>runtime.user?.id||null,api,notice:message=>toast(message),text:t,
 allBrowsers:()=>ui.workspaces.flatMap(w=>w.id===ui.workspaceId?ui.browsers:w.browsers),shownBrowsers:()=>ui.browsers,
 workspaceName:b=>(ui.workspaces.find(w=>(w.id===ui.workspaceId?ui.browsers:w.browsers).includes(b))||{}).name||'',
 changed:()=>{clearTimeout(linkRender);linkRender=setTimeout(()=>{render();persist();},50);}});
let linkRender=null;
// A view a link names (open-link.js: https://retis.ai/v/<key>; Alvin, 2026-12-02: "2 Universal links"), opened through the
// agent libraries' catalogs as the chooser and an AI app's open_phema open one: in this workspace, in a new window where
// there's room, never rearranging the others. It waits for the starter workspace and for a sign-in. A Retis Window
// opens none.
const viewLinks=RETIS?null:createViewLinks({notice:toast,text:t,signedIn:()=>!!runtime.user&&!sessionTransition,
 open:async key=>{const clear=openingIndicator(t,'Opening Phema…');try{return !!await phemaSelector.openByKey({key,options:{arrange:false}});}finally{clear();}}});
// A page an open agent view asks for (bridge.openPhema; Alvin, 2026-12-02: "Approve views open"), by the catalog key its
// library lists it under, opened from that catalog exactly as a link to it opens: in this workspace, in a new window
// where there's room, never rearranging the others. A Retis Window opens none.
setViewPageOpener(createPageOpener({text:t,retis:RETIS,
 open:async({prefix,key})=>{const clear=openingIndicator(t,'Opening Phema…');try{return !!await phemaSelector.openByKey({key,prefixes:[prefix],options:{arrange:false}});}finally{clear();}}}));
// The same program's page on another computer, or this one, that an open view asks for (bridge.openPlace; Alvin,
// 2026-12-13), opened as the Phema chooser opens the page kept for it: a new window, never rearranging the others.
setViewPlaceOpener(createPlaceOpener({text:t,retis:RETIS,
 open:async key=>{const clear=openingIndicator(t,'Opening Phema…');try{return !!await phemaSelector.openKept({key,options:{arrange:false}});}finally{clear();}}}));
// A call an open view sends to the same program at another of its places (bridge.invokeAt; T-CC2, Alvin, 2026-12-14):
// through the page this Terminal keeps for that place, opened as an instance with no window. It opens nothing on
// screen, so a Retis Window sends them too.
setViewPlaceCaller(createPlaceCaller({request:api,toEntry:phemaToEntry,text:t,kept:key=>phemaSelector.keptPhema({key})}));
await restore();
reloadLinks();
if(!RETIS)installSideRail();
// Separate windows: the toolbar's first draw already knows which of its Retis Windows are open.
if(SEPARATE()){
  retisOpen=await openRetisWindows(terminalWindow())||new Set();await loadScreens();
  // The installed app opens as the toolbar strip, where its window was.
  if(APP_WINDOW&&innerHeight>TOOLBAR_HEIGHT+40)fitStrip();
  // The small toolbar takes the strip's height once, as closing a dialog leaves it: a browser may open it shorter than
  // its row (#1205). Its width stays the one it opened at, its words' (sizeStripToWords), not yet measured here.
  if(TOOLBAR_SMALL&&Math.abs(innerHeight-TOOLBAR_HEIGHT)>2)try{resizeTo(outerWidth,TOOLBAR_HEIGHT+Math.max(0,outerHeight-innerHeight));}catch{}
}
await reopenLastWindows();

render();
if(location.hash==='#plaza'){ui.settingsTab='plaza';openModal('settings');history.replaceState({},'',location.pathname+location.search);}
// At start, open Plaza account when this window has no Plaza or isn't signed in to its public Plaza.
// A window whose sign-in expires reloads, so this also covers losing the sign-in.
const openPlazaAccount=()=>{if(!document.querySelector('dialog[open]')){ui.settingsTab='plaza';openModal('settings');}};
const plazaAccountAtStart=()=>{if((!runtime.plaza.localOnly&&!runtime.plaza.url)||(runtime.plaza.delegatedLogin&&!runtime.user))openPlazaAccount();};
// A new installation asks for its language first, then shows Plaza account in that language.
const installationLanguage=runtime.installationLanguage||{};
// A window whose account's language is known while Plaza can't be reached isn't asked either.
if(RETIS){}
// The hosted Terminal (canChoose false) asks once per browser too, and keeps the choice in the browser (signed out) or
// the account (signed in); only the Terminal's own page sets the installation's language (A2). A page whose Terminal
// didn't say (no bootstrap) asks nothing.
else if(!installationLanguage.value&&!runtime.settings.preferences?.uiLanguage&&!runtime.plazaUnreachable?.uiLanguage&&(installationLanguage.canChoose||installationLanguage.canChoose===false&&!savedLocale()))
 openLanguageChoice({onChoose:async value=>{
  if(runtime.user&&installationLanguage.canChoose)await api('/api/installation-language',{method:'PUT',body:{uiLanguage:value}}).catch(()=>{});
  setLocale(value);  // signed out, this saves the installation's language; signed in, the account's
 }}).then(()=>{plazaAccountAtStart();return openStarterWorkspace();}).finally(()=>viewLinks?.start());
else {plazaAccountAtStart();openStarterWorkspace().finally(()=>viewLinks?.start());}


const phemaWatcher=watchPhemaChanges(api,{
 blocked:()=>sessionTransition||!!gesture||ui.browsers.some(b=>b.editMode||phemaEditGesture(b))||
  !!document.querySelector('dialog[open],[data-tv-busy="true"]')||document.activeElement?.matches('input,textarea,select,[contenteditable="true"]'),
 beforeReload:async()=>{
  if(runtime.user)return persist();
  captureWorkspace();
  saveReloadDraft(scopedStorage(),{version:2,activeWorkspaceId:ui.workspaceId,
   workspaces:ui.workspaces.map(workspaceSnapshot),settings:{density:ui.density,sidebarCollapsed:ui.sidebarCollapsed}});
  return true;
 },
 refreshLayouts:async()=>{
  if(!runtime.user)return;
  const browsers=ui.browsers.filter(b=>b.id===ui.activeId),result=await refreshSavedLayouts(browsers,api);
  if(result.updated){render();await persist();}
 }
});
window.addEventListener('pagehide',()=>phemaWatcher.close(),{once:true});

document.addEventListener('connected:settings',()=>{if(ui.modal==='settings')renderModal();});
// Mark open browsers whose Phema has a running scheduled run, in place, so open views stay mounted.
document.addEventListener('scheduled-runs:changed',()=>{
  const running=runningPhemas();
  for(const b of ui.browsers){
    const small=document.querySelector(`.browser-nav-item[data-id="${CSS.escape(b.id)}"] small`);if(!small)continue;
    const on=running.has(browserState(b).phema?.id);let mark=small.querySelector('.browser-running');
    if(on&&!mark){mark=document.createElement('span');mark.className='browser-running';mark.textContent=' '+t('· Running');small.append(mark);}
    if(!on&&mark)mark.remove();
  }
});

loadCatalog().catch(error=>{runtime.catalogError=error.message;});

onWindowSignIn(async()=>{
 sessionTransition=true;
 try{
  await connect({requireUser:true});
  // Recreate account-scoped clients instead of keeping the guest cache/revision.
  const request=(path,options={})=>api(path,{...options,...(!options.method||options.method==='GET'?{signal:AbortSignal.timeout(10000)}:{})});
  workspaceClient=new WorkspaceClient(request,scopedStorage());
  await restore({strict:true});
  reloadLinks();
  applyAccountTheme();
  
  closeModal();
  sessionTransition=false;
  render();
  // Say which account this window now uses, so a finished sign-in is not mistaken for nothing happening.
  if(runtime.user?.name||runtime.user?.email)toast(t('Signed in as {0}.',accountName(runtime.user)||runtime.user.email));
  // An account with no saved workspace yet starts on its Plaza's starter workspace; a link that waited for the sign-in
  // opens after it.
  openStarterWorkspace().finally(()=>viewLinks?.resume());
  // Browsers opened before this sign-in (or before access was approved) load their data now, the same as ↻ Reload Phema on each.
  const opened=new Set(ui.browsers.map(b=>b.id));
  setTimeout(()=>{for(const button of document.querySelectorAll('[data-action="reload-phema"][data-id]'))if(opened.has(button.dataset.id)&&!button.disabled)button.click();},0);
  loadCatalog().catch(error=>{runtime.catalogError=error.message;});
  // Layout checks must not delay account adoption or a usable workspace.
  const browsers=ui.workspaces.flatMap(w=>w.browsers);
  refreshSavedLayouts(browsers,api).then(result=>{
   if(result.updated){render();toast(result.updated===1?t('1 layout updated from App Consultant.'):t('{0} layouts updated from App Consultant.',result.updated));}
  }).catch(()=>{});
 }finally{sessionTransition=false;}
});

document.addEventListener('click',async event=>{
 const action=event.target.closest('[data-workspace-action]')?.dataset.workspaceAction;if(!action)return;
 if(action==='saved-library'){
  try{
   await persist();const {records}=await api('/api/workspace-library');
   const dialog=document.createElement('dialog');dialog.className='config-dialog';
   dialog.innerHTML=uiHTML`<div class="config-dialog-body"><h2>Saved account workspaces</h2>${records.map((r,i)=>r.workspaces.map(w=>uiHTML`<p><strong>${esc(workspaceName(w))}</strong> · ${w.browsers} ${label('browsers')} <button data-load-account-workspace="${i}" data-workspace-id="${esc(w.id)}">Load copy</button></p>`).join('')).join('')}<p data-library-status role="status"></p><button data-library-close>Close</button></div>`;
   document.body.append(dialog);dialog.showModal();dialog.addEventListener('close',()=>dialog.remove(),{once:true});
   dialog.addEventListener('click',async e=>{
    if(e.target.closest('[data-library-close]'))dialog.close();
    const button=e.target.closest('[data-load-account-workspace]');if(!button)return;
    button.disabled=true;
    try{
     const {document}=await api('/api/workspace-library?key='+encodeURIComponent(records[Number(button.dataset.loadAccountWorkspace)].key));
     const selected=document.workspaces.find(w=>w.id===button.dataset.workspaceId);
     const copy={...selected,id:crypto.randomUUID(),name:(selected.name+' · copy').slice(0,60),updatedAt:Date.now(),browsers:selected.browsers.map(b=>({...b,previewId:crypto.randomUUID()}))};
     const imported=await api('/api/workspace-state/import',{method:'POST',body:{document:{version:2,activeWorkspaceId:copy.id,workspaces:[copy],settings:{}}}});
     await api('/api/workspace-state',{method:'PUT',body:{revision:imported.revision,document:{...imported.document,activeWorkspaceId:copy.id}}});
     location.reload();
    }catch(error){dialog.querySelector('[data-library-status]').textContent=error.message;button.disabled=false;}
   });
  }catch(error){toast(error.message);}
  return;
 }
 // Deleting a workspace asks first, in a row under its button; Delete there deletes it.
 if(action==='delete'){
  const row=event.target.closest('.workspace-save-row'),current=currentWorkspace();if(!row||!current)return;
  row.parentElement.querySelector('.workspace-confirm')?.remove();
  const ask=document.createElement('div');ask.className='workspace-confirm';ask.setAttribute('role','alertdialog');ask.setAttribute('aria-labelledby','workspace-confirm-text');
  ask.innerHTML=uiHTML`<p id="workspace-confirm-text">${label('Delete the workspace “{0}” ({1} pages)? You can bring it back from Workspace history.',workspaceName(current),String(ui.browsers.length))}</p><button class="button subtle danger" data-workspace-action="delete-confirmed">Delete</button><button class="button subtle" data-workspace-action="delete-cancel">Cancel</button>`;
  row.after(ask);ask.querySelector('[data-workspace-action="delete-cancel"]').focus();return;
 }
 if(action==='delete-cancel'){
  const ask=event.target.closest('.workspace-confirm'),row=ask?.previousElementSibling;ask?.remove();
  row?.querySelector('[data-workspace-action="delete"]')?.focus();return;
 }
 // Import is a button like the others beside it (reached with Tab); it opens the file chooser next to it.
 if(action==='import'){event.target.closest('dialog,.modal')?.querySelector('[data-workspace-import]')?.click();return;}
 captureWorkspace();const w=currentWorkspace();
 if(action==='export'){const blob=new Blob([JSON.stringify({contract:'attas.workspace/1',workspace:workspaceSnapshot(w)},null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=w.name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
 if(action==='legacy'){const legacy=readWorkspaceStore(localStorage);if(!legacy.data){toast(t(legacy.error||'No legacy workspace found.'));return;}if(ui.workspaces.length+legacy.data.workspaces.length>32){toast(t('Workspace limit reached.'));return;}for(const saved of legacy.data.workspaces){const copy={...saved,id:crypto.randomUUID(),name:saved.name+' imported',browsers:saved.browsers.map(b=>({...createBrowser(b.command,b.customLayout),frame:b.frame,terminalDocumentId:b.terminalDocumentId,range:b.range,sourceMode:b.sourceMode||'parameters',contentSnapshotId:b.contentSnapshotId,uiLanguage:validLocale(b.uiLanguage)?b.uiLanguage:null,messages:normalizeMessages(b.messages),discussionDrafts:normalizeDiscussionDrafts(b.discussionDrafts),interactionDrafts:normalizeInteractionDrafts(b.interactionDrafts),fieldBindings:normalizeFieldBindings(b.fieldBindings),contentOverrides:normalizeContentOverrides(b.contentOverrides),refreshOverrides:normalizeRefreshOverrides(b.refreshOverrides),instrumentOverrides:normalizeInstrumentOverrides(b.instrumentOverrides),parameterValues:normalizeResearchState(b.parameterValues),researchView:normalizeResearchState(b.researchView),commandDraft:b.commandDraft??b.command,commandOpen:b.commandOpen===true,layoutTabs:b.layoutTabs,layoutPublication:b.layoutPublication,consultantId:b.consultantId,unsupportedLayout:b.unsupportedLayout})),updatedAt:Date.now()};copy.activeId=copy.browsers[0]?.id;while(ui.workspaces.some(w=>w.name===copy.name))copy.name+=' copy';ui.workspaces.push(copy);}render();renderModal();toast(t('Legacy workspaces copied into this account.'));}
 if(action==='conflicts'){try{const {records}=await api('/api/workspace-state/conflicts');const dialog=document.createElement('dialog');dialog.className='config-dialog';dialog.innerHTML=uiHTML`<div class="config-dialog-body"><h2>Review saved drafts</h2>${records.map(r=>uiHTML`<p>${esc(new Date(r.updatedAt*1000).toLocaleString())} · ${r.document.workspaces.length} <button data-merge-draft="${esc(r.id)}">Merge saved draft</button></p>`).join('')}<button data-close-draft>Close</button></div>`;document.body.append(dialog);dialog.showModal();dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.addEventListener('click',async e=>{if(e.target.closest('[data-close-draft]'))dialog.close();const id=e.target.closest('[data-merge-draft]')?.dataset.mergeDraft;if(id){try{await api('/api/workspace-state/import',{method:'POST',body:{document:records.find(r=>r.id===id).document}});location.reload();}catch(error){toast(error.message);}}});}catch(error){toast(error.message);}return;}
 if(action==='history'){
  // The current version and each kept version with its picture (workspace-history.js).
  try{await openWorkspaceHistory({api,persist,storage:scopedStorage()});}catch(error){toast(error.message);}return;
 }
 if(action==='duplicate'){if(ui.workspaces.length>=32){toast(t('Workspace limit reached.'));return;}const copy=structuredClone(w);copy.id=crypto.randomUUID();copy.name=w.name+' copy';while(ui.workspaces.some(x=>x.name===copy.name))copy.name+=' copy';copy.browsers=copy.browsers.map(b=>({...b,id:'browser-'+nextId++}));copy.activeId=copy.browsers[0]?.id;ui.workspaces.push(copy);selectWorkspace(copy);render();renderModal();}
 if(action==='delete-confirmed'){const name=workspaceName(w);ui.workspaces=ui.workspaces.filter(x=>x.id!==w.id);if(!ui.workspaces.length)ui.workspaces.push({id:crypto.randomUUID(),name:DEFAULT_WORKSPACE,browsers:[],activeId:null,focus:false,arrange:true,updatedAt:Date.now()});selectWorkspace(ui.workspaces[0]);render();renderModal();toast(t('Deleted {0}.',name));}
});
document.addEventListener('change',async event=>{
 if(!event.target.matches('[data-workspace-import]'))return;
 // Why a file can't be imported is a catalog sentence, in the viewer's language; never the browser's own error text (a
 // file that can't be read, one that isn't JSON, JSON with no workspace in it, or any other shape that isn't one).
 // A file can come from anyone, and says itself who owns each page in it: those owner stamps are left out, nested pages'
 // included, so each page asks for approval here instead of opening on an owner this person trusts.
 let imported;
 try{const f=event.target.files[0];if(!f||f.size>500000)throw new Error(t('Workspace must be smaller than 500 KB.'));let text;try{text=await f.text();}catch{throw new Error(t("This file couldn't be read."));}let doc;try{doc=JSON.parse(text,(key,value)=>key==='phemacast:owner'?undefined:value);}catch{throw new Error(t("This file isn't a workspace. Choose a file saved with “Export workspace”."));}if(ui.workspaces.length>=32)throw new Error(t('Workspace limit reached.'));if(doc?.contract!=='attas.workspace/1')throw new Error(t('Unsupported workspace format.'));const w=doc.workspace;if(!w||typeof w!=='object'||Array.isArray(w))throw new Error(t("This file isn't a workspace. Choose a file saved with “Export workspace”."));if(!Array.isArray(w.browsers)||w.browsers.length>12)throw new Error(t('Invalid browser list.'));const browsers=w.browsers.map(b=>{const unsupported=b.unsupportedLayout||(b.customLayout&&!normalizeLayoutEntry(b.customLayout)?b.customLayout:null);return {...createBrowser(typeof b.command==='string'?b.command:'AAPL',unsupported?null:b.customLayout),uiLanguage:validLocale(b.uiLanguage)?b.uiLanguage:null,frame:b.frame&&['x','y','width','height'].every(k=>Number.isFinite(b.frame[k])&&b.frame[k]>=0)?b.frame:null,range:['1D','1W','1M','3M','1Y'].includes(b.range)?b.range:'1M',messages:normalizeMessages(b.messages),discussionDrafts:normalizeDiscussionDrafts(b.discussionDrafts),interactionDrafts:normalizeInteractionDrafts(b.interactionDrafts),fieldBindings:normalizeFieldBindings(b.fieldBindings),contentOverrides:normalizeContentOverrides(b.contentOverrides),refreshOverrides:normalizeRefreshOverrides(b.refreshOverrides),instrumentOverrides:normalizeInstrumentOverrides(b.instrumentOverrides),parameterValues:normalizeResearchState(b.parameterValues),researchView:normalizeResearchState(b.researchView),commandDraft:b.commandDraft??b.command,commandOpen:b.commandOpen===true,layoutTabs:b.layoutTabs,layoutPublication:b.layoutPublication,consultantId:b.consultantId,unsupportedLayout:unsupported};});imported={id:crypto.randomUUID(),name:String(w.name||'Imported workspace').slice(0,60),browsers,activeId:browsers[0]?.id,focus:false,arrange:false,updatedAt:Date.now()};}
 catch(error){toast(error?.constructor===Error?error.message:t("This file isn't a workspace. Choose a file saved with “Export workspace”."));return;}  // the sentences above are plain Errors; what the browser throws isn't shown
 while(ui.workspaces.some(x=>x.name===imported.name))imported.name+=' copy';captureWorkspace();ui.workspaces.push(imported);selectWorkspace(imported);render();renderModal();
});

document.addEventListener('browser:interaction',()=>{persist();rememberSources();});





installPhemaEdit({find:id=>ui.browsers.find(b=>b.id===id),render:renderPhemaBrowser});

// What an AI app this window approved asks it to show (ai-commands.js, mcp_access.py): the same actions a click takes,
// then the usual save. Each answers with what the window shows afterwards.
function aiDescribe(){
 captureWorkspace();
 const w=currentWorkspace();
 // Separate windows: the screens (numbered left to right, as arrange takes them) and, for each Browser in a window
 // of its own, whether that window is open, on which screen, and where inside that screen's usable area (P5).
 const screens=aiScreens(),screenOf=b=>{const on=matchScreen(b.placement?.screen);return on?screens.findIndex(s=>sameScreen(s,on))+1||null:null;};
 return {layout:SEPARATE()?'separate':'single',...(SEPARATE()||ui.browsers.some(ownWindow)?{screens:screens.map((s,i)=>({number:i+1,label:s.label||null,width:s.width,height:s.height,primary:s.primary}))}:{}),
  workspace:{id:w.id,name:w.name},maximized:!!ui.focus,
  // Each window's place on the canvas (pixels), so an AI app can place one beside another (arrange place).
  canvas:canvasBounds(),
  // Each window's title as its Phema gives it, and as the window shows it in its language (`shownTitle`, where they
  // differ) with the number the sidebar shows (01, 02…), so an AI app names a window as the person sees it (N12, N14).
  windows:ui.browsers.map((b,i)=>({id:b.id,title:aiTitle(b),...(aiShownTitle(b)!==aiTitle(b)?{shownTitle:aiShownTitle(b)}:{}),
   number:String(i+1).padStart(2,'0'),remoteId:remoteIdOf(b.id)||(ownWindow(b)?retisRemote.get(b.previewId)||null:null),...(ownWindow(b)?{ownWindow:true}:{}),parameters:b.parameterValues||{},front:b.id===ui.activeId,
   ...(ownWindow(b)?{ownWindow:true,open:retisOpen.has(b.previewId)||!SEPARATE(),
     ...(b.placement?.rect?{screen:screenOf(b),place:{x:b.placement.rect.x,y:b.placement.rect.y,width:b.placement.rect.width,height:b.placement.rect.height}}:{})}
    :b.frame?{place:{x:Math.round(b.frame.x),y:Math.round(b.frame.y),width:Math.round(b.frame.width),height:Math.round(b.frame.height)}}:{}),
   ...(b.poppedTabs?{tabsInOwnWindows:Object.keys(b.poppedTabs)}:{}),
   ...(b.sourceMode==='snapshot'?{showing:'snapshot'}:{})})),
  workspaces:ui.workspaces.map(x=>({id:x.id,name:x.name,current:x.id===w.id,browserWindows:x.id===w.id?ui.browsers.length:x.browsers.length}))};
}
const aiTitle=b=>String(b.design?.title||b.customLayout?.name||b.command||'Browser').slice(0,120);
const aiShownTitle=b=>String(aiSay(b)(b.design?.title||b.customLayout?.name||b.command||'Browser')).slice(0,120)||aiTitle(b);
function aiBrowser(id){const b=ui.browsers.find(x=>x.id===id)||ui.browsers.find(x=>remoteIdOf(x.id)===id)||ui.browsers.find(x=>ownWindow(x)&&retisRemote.get(x.previewId)===id);if(!b)throw new Error('No Browser window in the current workspace has that id; show_window lists them.');return b;}
// The agent views a Browser window shows, by panel (its path in the window), with their host handles.
function aiViews(b,panel){
 const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);if(!node)return [];
 return mountedAgentViews(node).map(({root,reference,handle})=>{
  const surface=root.closest('[data-content-interaction]'),path=surface?surface.dataset.contentInteraction.split('/').slice(1).filter(Boolean).join('/'):'';
  return {root,handle,panel:viewPanel({path,surface:surface?.dataset.panelId,viewId:reference?.viewId},b.design?.layout?.children),title:String(b.design?.title||reference?.viewId||'Agent view').slice(0,120)};
 }).filter(view=>!panel||view.panel===panel);
}
// The declarative controls a Browser window draws (phemacast control-forms.js and control-table.js), by panel.
function aiControlHosts(b,panel){
 const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);if(!node)return [];
 return [...node.querySelectorAll('[data-installed-renderer],[data-table-host]')].filter(host=>host._aiControls).map(host=>{
  const surface=host.closest('[data-content-interaction]'),path=surface?surface.dataset.contentInteraction.split('/').slice(1).filter(Boolean).join('/'):'';
  return {host,panel:path||'panel'};
 }).filter(item=>!panel||item.panel===panel);
}
// The screens as AI apps number them: left to right, then top to bottom; this page's screen when none can be listed.
function aiScreens(){return (screenList?.length?[...screenList]:[thisScreen()]).sort((a,b)=>a.left-b.left||a.top-b.top);}
function aiScreen(name){
  if(name==null||name==='')return thisScreen();
  const list=aiScreens(),number=Number(name);
  const found=Number.isInteger(number)&&number>=1&&number<=list.length?list[number-1]:list.find(s=>s.label&&s.label===String(name));
  if(!found)throw new Error('No screen is numbered or named that; show_window lists them.');
  return found;
}
function aiWorkspace(key){const w=key?ui.workspaces.find(x=>x.id===key||x.name===key):currentWorkspace();if(!w)throw new Error('No workspace has that id or name.');return w;}
// The notice of an AI app's action (ai-notices.js): its title shows as a short pop-up, and the centre keeps it with its
// detail. A page is named by its title in the interface's language and the symbol it shows, a field by its own label.
const aiSay=b=>text=>resolveUIMessage([uiBundle(b?.customLayout)],currentLocale(),String(text),(_locale,key)=>t(key));
const aiPage=b=>pageName(b?.design?.title||b?.customLayout?.name||b?.command,browserSymbol(b),aiSay(b));
const aiFields=(b,before,after,options={})=>changedFields(before,after,{params:b?.design?.params,say:aiSay(b),...options});
const aiSaid=(by,notice)=>{if(by&&notice)toast(notice.title,{body:notice.body});};
async function aiSave(by,notice,draw=render){draw();aiSaid(by,notice);if(!await persist())throw new Error(ui.storageError||'This window could not save its workspace.');}
// The notice for one declarative control used: which field, from what to what, or which button or row.
function controlNotice(by,{b,page,say,name,item,op,before,value,row,column}){
 if(op==='click')return aiNotice(by,'press',[page,name]);
 if(op==='select_row')return aiNotice(by,'row',[page],[changeLine({label:t('Table row'),after:row+1})]);
 if(op==='set_cell'){
  const header=(item?.columns||[]).find(c=>c.name===column)?.header;
  return aiNotice(by,'cell',[page],[changeLine({label:t('{0}, row {1}',fieldLabel(header,column,say),row+1),after:value,hidden:secretName(column,header)})]);
 }
 // A control tied to a page value may have held it to its limits: that value is what it shows now.
 const now=b.parameterValues||{},keys=[...new Set([...Object.keys(before),...Object.keys(now)])].filter(key=>JSON.stringify(before[key])!==JSON.stringify(now[key]));
 const after=controlValue(item,keys.length===1&&Object.hasOwn(now,keys[0])?now[keys[0]]:value,say),was=controlValue(item,item?.value,say);
 const same=JSON.stringify(was??'')===JSON.stringify(after??'');
 return fieldsNotice(by,page,same?[]:[changeLine({label:name,before:item&&Object.hasOwn(item,'value')?was??null:undefined,after,hidden:secretName(name,item?.control,...keys)})]);
}
const aiDecision=answer=>({allowed:answer===true,answered:answer!==null});
const aiCommands={
 describe:async()=>aiDescribe(),
 // Allow, Deny or no answer (null) within the seconds the server gives (ANSWER_SECONDS in mcp_access.py).
 confirm_spend:async({points,what,titles,seconds},by,{signal}={})=>aiDecision(await askToSpend({by,points,what:titleIn(what,titles,currentLocale()),seconds,signal},{label,html:uiHTML})),
 // An AI app's open never rearranges the person's windows (Alvin, 2026-11-27: "never rearrange automatically unless
 // user ask for it"): the new window takes a free spot or cascades, and a workspace it makes starts with Arrange
 // windows off. Tiling is the person's choice, or `arrange` tile at their request.
 // The agent libraries' Phemas for `query` (search_phemas): what the Phema chooser lists from them.
 // `library`: only the library so named, when an agent's open is looked up before its card (release 0.3.1 T1).
 catalog_phemas:async({query='',library=null})=>phemaSelector.searchLibraries({query,library}),
 open_phema:async({phema,library=null,parameters={},where='newPanel'},by)=>{
  // "Local" is this account's own library, as search_phemas names it; any other library is an agent's catalog
  // (R03-UI-01, Alvin 2026-12-12: "Approve the fix").
  const local=!library||String(library).trim().toLowerCase()==='local';
  const listed=local?(await api('/api/kept-phemas'))?.phemas||[]:[];
  // By id, key or name, or a name it gives in another language, as the window shows it (個股頁; N3).
  const wanted=String(phema??'').trim().toLowerCase(),names=r=>[r.name,...Object.values(r.extensions?.['phemacast:ui']?.messages?.[r.name]||{})];
  const row=listed.find(r=>r.id===phema||r.source?.key===phema||r.name===phema)||listed.find(r=>names(r).some(text=>typeof text==='string'&&text.trim().toLowerCase()===wanted));
  // Not kept here: a Phema of an agent library (a catalog), opened as the chooser opens it. "Local" named while this
  // account's library has no such page: the one catalog that has it, and only one (release 0.3.1 T1).
  if(!row){
   if(where==='newWorkspace')throw new Error('A catalog Phema opens in the current workspace; switch workspace first.');
   const opened=await phemaSelector.openFromLibrary({name:phema,library:local?null:library,options:{arrange:false}});
   if(!opened)throw new Error(library&&local?'No Phema in this account\'s library (Local) has that id or name; search_phemas lists them.'
    :'No Phema in this account\'s library or its agents\' catalogs is named that; search_phemas lists them.');
   const shown=active();
   aiWindowOpened(shown);
   const was=shown?.parameterValues;
   if(shown&&parameters&&Object.keys(parameters).length)shown.parameterValues={...(shown.parameterValues||{}),...parameters};
   await aiSave(by,aiNotice(by,'open',[aiPage(shown)],aiFields(shown,was,shown?.parameterValues,{opening:true})));
   return {...aiDescribe(),opened:shown?.id||null,from:opened.library};
  }
  const kept=await api('/api/kept-phemas/'+encodeURIComponent(row.id));
  if(where==='newWorkspace'){
   if(ui.workspaces.length>=32)throw new Error('This Terminal supports up to 32 workspaces.');
   captureWorkspace();let name=String(row.name||phema).slice(0,56);
   for(let n=2;ui.workspaces.some(w=>w.name===name);n++)name=String(row.name||phema).slice(0,52)+' '+n;
   const w={id:crypto.randomUUID(),name,updatedAt:Date.now(),browsers:[],activeId:null,focus:false,arrange:false,terminalDraft:''};
   ui.workspaces.push(w);selectWorkspace(w);
  }
  await openSelectedPhema({phema:kept.phema,settings:kept.settings||null,sourceMode:'parameters',target:'new',selectionKey:row.source?.key||null,arrange:false});
  const opened=active();
  aiWindowOpened(opened);
  const was=opened?.parameterValues;
  if(opened&&parameters&&Object.keys(parameters).length)opened.parameterValues={...(opened.parameterValues||{}),...parameters};
  await aiSave(by,aiNotice(by,where==='newWorkspace'?'openInNewWorkspace':'open',[aiPage(opened)],aiFields(opened,was,opened?.parameterValues,{opening:true})));
  return {...aiDescribe(),opened:opened?.id||null};
 },
 set_parameters:async({window,values},by)=>{const b=aiBrowser(window),page=aiPage(b),was=b.parameterValues;b.parameterValues={...(b.parameterValues||{}),...values};
  await aiSave(by,fieldsNotice(by,page,aiFields(b,was,b.parameterValues)));return {window:b.id,parameters:b.parameterValues};},
 arrange:async({action,window,workspace,x,y,width,height,screen:screenName},by)=>{
  // A Browser in a Retis Window of its own moves with the system's windows: on a screen, at x, y inside its usable
  // area; maximize fills that screen; tile and gather share the screens out (P5). The canvas keeps its own arranging.
  const own=window?aiBrowser(window):null;
  // One notice for the whole arrangement; tiled or gathered pages are listed in its detail.
  const said=()=>action==='switch'?aiNotice(by,'switchWorkspace',[workspaceName(currentWorkspace())])
   :['tile','gather'].includes(action)?aiNotice(by,action,[],[changeLine({label:t('Pages'),after:ui.browsers.length})].concat(ui.browsers.map(aiPage)))
   :aiNotice(by,action,own?[aiPage(own)]:[]);
  if(SEPARATE()||(own&&ownWindow(own))){
    // Which windows are open now: in One window the toolbar's list isn't kept, for a Phema popped out of the canvas.
    if(!SEPARATE())retisOpen=await openRetisWindows(terminalWindow())||retisOpen;
    // Each window moves itself and says where it is then; the answer waits for that, as a browser may ignore a move.
    const confirm={confirm:true};let moves=[];
    if(action==='switch'){const w=aiWorkspace(workspace);captureWorkspace();selectWorkspace(w);
      if(SEPARATE())for(const b of ui.browsers)if(!retisOpen.has(b.previewId))b.openWindow=true;}
    else if(action==='gather')moves=gatherWindows(confirm);
    else if(action==='tile')moves=screenName==='all'?tileEveryScreen(confirm):tileWindows(aiScreen(screenName),undefined,confirm);
    else if(action==='place'||action==='maximize'){
      if(!own)throw new Error('Name the Browser window to '+action+'.');
      if(!retisOpen.has(own.previewId))throw new Error('That Browser window is closed; open it from the toolbar first.');
      const on=screenName!=null?aiScreen(screenName):matchScreen(own.placement?.screen)||thisScreen();
      if(action==='maximize')moves=[placeRetisWindow(own,{x:on.availLeft,y:on.availTop,width:on.availWidth,height:on.availHeight},confirm)];
      else{
        // Inside the screen, where a browser would keep it anyway, so the place it answers with can be checked.
        const w=Math.min(width,on.availWidth),h=Math.min(height,on.availHeight);
        moves=[placeRetisWindow(own,{x:on.availLeft+Math.min(x,on.availWidth-w),y:on.availTop+Math.min(y,on.availHeight-h),width:w,height:h},confirm)];
      }
    }
    else if(action==='front'){if(!own)throw new Error('Name the Browser window to bring to the front.');bus.send('raise',{key:own.previewId});}
    else if(action==='restore'){}
    else throw new Error('Arrange front, maximize, tile, gather, switch or place.');
    const missed=(await Promise.all(moves)).map(done=>({b:done.b,not:placeNotDone(done)})).filter(row=>row.not.length);
    const ask='Ask the person to use the toolbar\'s Arrange menu, or to ';
    let note=null;
    if(missed.length&&(action==='place'||action==='maximize')){
      const not=missed[0].not;
      if(not.includes('move')&&not.includes('resize'))throw new Error('The browser didn\'t let that window move or resize as asked; show_window gives where it is. '+ask+'move it by hand.');
      note=not.includes('unknown')?'That window didn\'t say where it is now; call show_window to see whether it moved.'
        :not.includes('move')?'The browser resized that window but didn\'t let it move. '+ask+'move it by hand.'
        :'The browser moved that window but didn\'t let it resize. '+ask+'resize it by hand.';
    }
    else if(missed.length)note=missed.length+' of these windows didn\'t move or resize as asked, or didn\'t say where they are (notMoved lists them); the browser may not let the Terminal move them. '+ask+'move them by hand.';
    await aiSave(by,said());
    return {...aiDescribe(),...(note?{note}:{}),...(missed.length&&!(action==='place'||action==='maximize')?{notMoved:missed.map(row=>row.b.id)}:{})};
  }
  if(action==='switch'){const w=aiWorkspace(workspace);captureWorkspace();selectWorkspace(w);}
  // As moving and resizing it by hand does: it keeps that place, which the window opens at again (rememberPlace).
  else if(action==='place'){const b=aiBrowser(window);if(ownWindow(b))throw new Error('That Browser window is open in its own window; arrange places windows on this canvas only.');ui.focus=false;ui.arrange=false;b.frame=normalizeFrame({x,y,width,height},canvasBounds());bringToFront(b.id);rememberPlace(b);}
  else if(action==='tile'){ui.focus=false;ui.arrange=true;}
  else if(action==='restore')ui.focus=false;
  else if(action==='maximize'){const b=aiBrowser(window);if(ownWindow(b))throw new Error('That Browser window is open in its own window; arrange places windows on this canvas only.');ui.activeId=b.id;ui.focus=true;}
  else if(action==='front'){const b=aiBrowser(window);if(ownWindow(b))bus.send('raise',{key:b.previewId});else bringToFront(b.id);}
  else if(action==='gather')throw new Error('Gather moves windows of their own; this Terminal window shows one window.');
  else throw new Error('Arrange front, maximize, restore, tile, switch or place.');
  await aiSave(by,said());return aiDescribe();
 },
 // Saved content instead of live content, or live content again, as Phema content's Apply does; the window keeps the choice.
 show_snapshot:async({window,snapshot=null},by)=>{
  const b=aiBrowser(window),remote=remoteIdOf(b.id);
  if(!remote)throw new Error('That Browser window is still opening; try again in a moment.');
  const body=snapshot?{sourceMode:'snapshot',snapshotId:snapshot}:{sourceMode:'parameters'};
  await api('/api/instances/'+remote+'/content',{method:'POST',body});
  b.sourceMode=body.sourceMode;b.contentSnapshotId=snapshot||null;
  await aiSave(by,aiNotice(by,snapshot?'showSnapshot':'showLive',[aiPage(b)]));
  return {window:b.id,showing:snapshot?'snapshot':'live',...(snapshot?{snapshot}:{})};
 },
 // A kept version of this window's workspaces, as Workspace history's Restore does: the version it replaces stays in
 // the history. The page reloads to show it once the answer is on its way.
 restore_version:async({revision},by)=>{
  await persist();
  const {records,current}=await api('/api/workspace-state/revisions');
  if(!current)throw new Error('This window has no saved workspace yet.');
  if(!records.some(r=>r.revision===revision))throw new Error('This window keeps no version with that revision; workspace_history lists them.');
  await api('/api/workspace-state/rollback',{method:'POST',body:{previousRevision:revision,revision:current.revision}});
  const saved=records.find(r=>r.revision===revision).updatedAt;
  aiSaid(by,aiNotice(by,'restoreVersion',[],saved?[changeLine({label:t('Saved at'),after:displayDateTime(new Date(saved*1000).toISOString())})]:[]));
  setTimeout(()=>location.reload(),1500);
  return {restored:revision,replaced:current.revision};
 },
 // This window's name in its title bar and browser tab, as Settings → Terminal window name saves it.
 // A settings change an AI app or an agent asks for (mcp_access.py settings), saved as Settings saves it; the theme shows
 // at once, the language and formats once the window reloads.
 change_settings:async({values},by)=>{
  const saved=await api('/api/settings',{method:'PUT',body:values||{}}),was=runtime.settings.preferences;
  runtime.settings.preferences={...runtime.settings.preferences,...saved};
  applyAccountTheme();applySessionName();render();aiSaid(by,aiNotice(by,'settings',[],changedSettings(was,runtime.settings.preferences,values)));
  return {settings:saved,reload:['uiLanguage','displayFormat','displayTimezone','specifiedTimezone','marketAppearance'].some(key=>key in (values||{}))};
 },
 rename_window:async({name},by)=>{
  const saved=await api('/api/settings',{method:'PUT',body:{sessionName:String(name??'')}});
  runtime.settings.preferences={...runtime.settings.preferences,sessionName:saved.sessionName||''};
  applySessionName();render();aiSaid(by,saved.sessionName?aiNotice(by,'renameWindow',[saved.sessionName]):aiNotice(by,'clearWindowName'));
  return {name:saved.sessionName||''};
 },
 // Closing asks the window's views first, as the × does (unsaved-work.js): with unsaved work it closes nothing and says
 // what is unsaved; with `save` it saves what can be saved here, as Save does, and closes only when nothing is left.
 // Don't Save stays the person's. A window whose views keep content in it, which closing would take, is never closed
 // here: it says what it keeps, and only the person closes it (D3). A closed one goes to Recently
 // closed, as the × takes it.
 close_window:async({window,save=false},by)=>{const b=aiBrowser(window),said=list=>list.map(({label,what,canSave})=>({label,what,canSave}));
  const keeps=browserKeeps(b);
  if(keeps.length)return {closed:false,window:b.id,keeps:keeps.map(({label,what})=>({label,what}))};
  let unsaved=browserUnsaved(b);
  if(unsaved.length&&save){
   const results=await unsavedWork.save(unsaved.filter(item=>item.canSave).map(item=>item.id),{saveRemote:saveInWindow});
   unsaved=browserUnsaved(b);
   if(unsaved.length)return {closed:false,window:b.id,unsaved:said(unsaved),notSaved:results.filter(r=>!r.saved).map(r=>String(r.reason||'').slice(0,200))};
  }
  else if(unsaved.length)return {closed:false,window:b.id,unsaved:said(unsaved)};
  const page=aiPage(b);closeToRecent(b);await aiSave(by,aiNotice(by,'close',[page]));return {...aiDescribe(),closed:true};},
 // A data panel's source, as the menu in its heading picks it; one source per schema: the Phema's default for a schema
 // (the Phema content dialog), a block's own choice for one of its schemas (its menu in Phema Edit), and whether blocks
 // show their sources (the Phema Edit toolbar). The Browser keeps each with its saved settings, as those menus do.
 choose_source:async({window,panel=null,source=null,operation='source',schema=null,show=null},by)=>{
  const b=aiBrowser(window),remote=remoteIdOf(b.id);
  if(!remote)throw new Error('That Browser window is still opening; try again in a moment.');
  const body=operation==='source-display'?{operation,show:show===true}
   :operation==='source-default'?{operation,schema,source}
   :operation==='source-block'?{operation,reference:panel,schema,source}
   :{operation:'source',source,...(panel?{reference:panel}:{})};
  const was=b.panelSources,answer=await api('/api/instances/'+remote+'/content',{method:'POST',body});
  b.contentOverrides=normalizeContentOverrides(answer.contentOverrides);
  if(answer.dataSources?.byPanel)b.panelSources=answer.dataSources.byPanel;
  document.dispatchEvent(new CustomEvent('browser:interaction'));
  // Drawn as the ▣ dialog's choice is (connected.js): only the data panels, so each block whose sources changed mounts
  // its view anew with them. A full render() puts the open views back as they were mounted (keepMounted), and each then
  // lost its Phema connection at its next read, the page's content overrides having changed.
  await aiSave(by,operation==='source-display'?aiNotice(by,show===true?'showSources':'hideSources',[aiPage(b)])
   :aiNotice(by,'source',[aiPage(b)],[changedSource(was,answer.dataSources?.byPanel,{operation,panel,schema,chosen:answer.dataSources?.chosen??null},aiSay(b))]),renderData);
  return {window:b.id,changed:answer.changed||[],chosen:answer.dataSources?.chosen??null,
   panels:Object.fromEntries(Object.entries(answer.dataSources?.byPanel||{}).map(([path,row])=>[path,row?.chosen??null]))};
 },
 capture:async({window,hide=[]})=>{
  const hidden=new Set(ui.browsers.filter(b=>hide.includes(remoteIdOf(b.id))).map(b=>b.id)),b=window?aiBrowser(window):null;
  const node=b?document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`):document.querySelector('.window-canvas');
  if(!node)throw new Error(b?'That Browser window is not showing; bring it to the front first.':'This window shows no workspace yet.');
  if(b&&hidden.has(b.id))throw new Error('That Browser window shows data its source\'s terms keep from AI apps.');
  return {...await captureForAI(node,{hidden,single:!!b}),window:b?.id||null};
 },
 // Both name the Browser process too (remoteId), so the server needs no second round trip to find it (mcp_access.py).
 view_actions:async({window,panel})=>{const b=aiBrowser(window);
  return {window:b.id,remoteId:remoteIdOf(b.id),views:aiViews(b,panel).map(v=>({panel:v.panel,title:v.title,ready:typeof v.handle?.action==='function',
   mountId:typeof v.handle?.mountId==='function'?v.handle.mountId()||null:null}))};},
 confirm_action:async({what,titles,seconds},by,{signal}={})=>aiDecision(await askToAllow({by,what:titleIn(what,titles,currentLocale()),seconds,signal},{label,html:uiHTML})),
 // An agent's confirm card (a data request item's `confirm`): its own words, and one of the Terminal's own buttons.
 confirm_call:async({what,lines,button,seconds},by,{signal}={})=>aiDecision(await askToConfirm({by,what,lines,button,seconds,signal},{label,esc,html:uiHTML})),
 // The view runs the action with its own code, as a click would. An edit can be undone for 60 s when the view says how
 // (viewUndo): its inverse runs through the view's own code, or the window's earlier parameter values are written back
 // and the view reloaded. An edit the view gives no way back for shows no Undo.
 view_action:async({window,panel,mountId,action,input={},effect,title:sent,titles},by)=>{
  const title=titleIn(sent,titles,currentLocale());
  const b=aiBrowser(window),view=aiViews(b,panel).find(v=>typeof v.handle?.mountId==='function'&&v.handle.mountId()===mountId);
  if(!view||typeof view.handle.action!=='function')throw new Error('That view was reopened or closed; list its actions again.');
  const before=effect==='edit'?structuredClone(b.parameterValues||{}):null;
  // A run action (a backtest, an analyst run) may take minutes; the server waits a little longer (mcp_access.py).
  let value=await view.handle.action(action,input,{by,timeoutMs:effect==='run'?280000:120000});
  const undo=effect==='edit'?viewUndo(view.handle,value):null;
  if(value&&typeof value==='object'&&!Array.isArray(value)&&Object.hasOwn(value,'undo')){value={...value};delete value.undo;}
  // Only fields the page names: the others are what the view keeps for itself. The centre keeps this notice too, as the
  // Undo card is gone after a minute.
  const notice=effect!=='read'&&by?aiNotice(by,'viewAction',[aiPage(b),title],before?aiFields(b,before,b.parameterValues,{titled:true}):[]):null;
  if(undo&&by){recordNotice(notice.title,'info',notice.body);undoToast({text:notice.title,onUndo:undo.parameters?async()=>{
   const now=b.parameterValues||{},patch={...before};for(const key of Object.keys(now))if(!Object.hasOwn(before,key))patch[key]=null;
   try{await setCompositionViewParameters(view.root,patch);}catch(error){toast(error.message);return;}
   document.querySelector('[data-action="reload-phema"][data-id="'+CSS.escape(b.id)+'"]')?.click();
  }:async()=>{
   try{await view.handle.action(undo.action,undo.input,{timeoutMs:120000});}catch(error){toast(error.message);}
  }},{label,html:uiHTML});}
  else aiSaid(by,notice);
  return {value,undo:!!undo};
 },
 controls:async({window,panel})=>{const b=aiBrowser(window),panels=new Map();
  for(const {host,panel:path} of aiControlHosts(b,panel)){const listed=host._aiControls.list();panels.set(path,[...(panels.get(path)||[]),...listed]);}
  return {window:b.id,remoteId:remoteIdOf(b.id),panels:[...panels].map(([path,controls])=>({panel:path,controls}))};},
 // A set or a click goes through the control's own commit and events, as the person's input would; a set can be
 // undone for 60 s by writing the window's parameter values back.
 use_control:async({window,panel,control,op,value,row,column},by)=>{
  const b=aiBrowser(window),hosts=aiControlHosts(b,panel).filter(({host})=>host._aiControls.list().some(c=>c.control===control));
  if(!hosts.length)throw new Error('No control by that name in that Browser window; controls lists them.');
  if(hosts.length>1)throw new Error('Several panels have a control by that name; name the panel.');
  const before=structuredClone(b.parameterValues||{}),arg=op==='select_row'||op==='set_cell'?{row,column,value}:value;
  // Its label and value as drawn now: using it may draw the page again.
  const say=aiSay(b),page=aiPage(b),host=hosts[0].host,item=controlItem(host,host._aiControls.list().find(c=>c.control===control));
  const name=controlLabel(host,item,{say}),result=host._aiControls.use(control,op,arg);
  const notice=controlNotice(by,{b,page,say,name,item,op,before,value,row,column});
  if(by&&(op==='set'||op==='set_cell')){recordNotice(notice.title,'info',notice.body);undoToast({text:notice.title,onUndo:async()=>{
   const now=b.parameterValues||{},patch={...before};for(const key of Object.keys(now))if(!Object.hasOwn(before,key))patch[key]=null;
   // In a tab's own window the Terminal page writes them (setBrowserParameters).
   if(b.soloTab){try{await setBrowserParameters(b.id,patch);}catch(error){toast(error.message);return;}}
   else{b.parameterValues=Object.fromEntries(Object.entries({...now,...patch}).filter(([,v])=>v!==null));await persist();}
   document.querySelector('[data-action="reload-phema"][data-id="'+CSS.escape(b.id)+'"]')?.click();
  }},{label,html:uiHTML});}
  else aiSaid(by,notice);
  return {panel:hosts[0].panel,control,result};
 },
 // Universal search as the command bar runs it (universal-search.js): pages, instruments, agents, workspaces, Recent and
 // actions from their owners, Open in for an item, and opening a result as choosing it does. Signing in and sending
 // feedback stay the person's.
 search:async({query,seconds})=>universalSearch.find(query,{seconds}),
 search_open_in:async({kind})=>({kind,pages:await universalSearch.openIn(kind)}),
 search_open:async({id,page=null},by)=>{
  const opened=await universalSearch.openResult(id,page,row=>row.kind==='action'&&AI_REFUSED_ACTIONS.has(row.open?.action)?'That action stays the person\'s.':'');
  const kind=opened.kind,name=opened.opened,shown=active();
  aiSaid(by,kind==='workspace'?aiNotice(by,'switchWorkspace',[name]):kind==='agent'?aiNotice(by,'openAgent',[name]):kind==='action'?aiNotice(by,'searchAction',[t(name)])
   :kind==='page'||!shown?aiNotice(by,'open',[shown?aiPage(shown):name]):aiNotice(by,'openFor',[aiSay(shown)(shown.design?.title||t('Page')),name]));
  return {...opened,...aiDescribe()};
 },
 // The side rail (side-rail.js): Favourites, Recent and My Files, a star, opening an item, saving open pages as a group
 // and renaming a saved group, with the functions its clicks run. Forgetting and deleting stay the person's.
 side_rail:async({action,section,kind,key,starred,newWorkspace,name,pages,linkGroup},by)=>{
  if(action==='list')return sideRail.sideRailForAI.list(section);
  let done;
  if(action==='star')done=await sideRail.sideRailForAI.star(kind,key,starred!==false);
  else if(action==='open')done=await sideRail.sideRailForAI.open(kind,key,{newWorkspace:newWorkspace===true});
  else if(action==='save_group')done=await sideRail.sideRailForAI.saveGroup({name,pages:Array.isArray(pages)?pages.map(String):[],linkGroup:linkGroup??null});
  else if(action==='rename_group')done=await sideRail.sideRailForAI.renameGroup(key,name);
  else throw new Error('List a section, star an item, open one, save a group or rename one.');
  aiSaid(by,action==='star'?aiNotice(by,done.starred?'star':'unstar',[done.name])
   :action==='save_group'?aiNotice(by,'saveGroup',[done.saved],[changeLine({label:t('Pages'),after:done.pages})])
   :action==='rename_group'?aiNotice(by,'renameGroup',[done.was,done.renamed])
   :aiNotice(by,{group:'openGroup',workspace:'switchWorkspace'}[done.kind]||'open',[done.kind==='workspace'?workspaceName({name:done.opened}):done.opened]));
  return action==='open'?{...done,...aiDescribe()}:done;
 },
 // Save a snapshot of a window, as its Save button does (window-save.js): its content under a label, with its picture
 // for the saved list. Copying the picture to the clipboard stays the person's.
 save_snapshot:async({window,label=null},by)=>{
  const b=aiBrowser(window),node=document.querySelector('[data-browser="'+b.id+'"]');
  if(!node)throw new Error('That window is not on screen in this workspace.');
  const saved=await saveWindow(b.id,node,b,label);
  aiSaid(by,aiNotice(by,'saveSnapshot',[aiPage(b)],label?[changeLine({label:t('Snapshot'),after:label})]:[]));
  return {saved:true,window:b.id,snapshot:saved.snapshotId};
 },
 save_workspace:async({action,workspace,name},by)=>{
  captureWorkspace();
  const w=aiWorkspace(workspace),was=workspaceName(w);let copied='';
  const clean=String(name||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,56);
  if(action==='rename'){if(!clean)throw new Error('Give the workspace a name.');if(ui.workspaces.some(x=>x!==w&&x.name===clean))throw new Error('Another workspace already has that name.');w.name=clean;}
  else if(action==='duplicate'){
   if(ui.workspaces.length>=32)throw new Error('This Terminal supports up to 32 workspaces.');
   const copy=structuredClone(w);copy.id=crypto.randomUUID();copy.name=clean||w.name+' copy';while(ui.workspaces.some(x=>x.name===copy.name))copy.name+=' copy';
   copy.browsers=copy.browsers.map(b=>({...b,id:'browser-'+nextId++}));copy.activeId=copy.browsers[0]?.id;ui.workspaces.push(copy);selectWorkspace(copy);copied=copy.name;
  }
  else if(action!=='save')throw new Error('Save, rename or duplicate a workspace.');
  await aiSave(by,action==='rename'?aiNotice(by,'renameWorkspace',[was,w.name]):action==='duplicate'?aiNotice(by,'duplicateWorkspace',[was,copied]):aiNotice(by,'saveWorkspace',[was]));return aiDescribe();
 },
 // A workspace by name or id: this window's own, or else the copy mcp_access.py found in another of the account's
 // Terminal windows, added as the workspace menu's Duplicate adds one. The other window keeps its own.
 open_workspace:async({workspace,copy},by)=>{
  captureWorkspace();
  const own=ui.workspaces.find(x=>x.id===workspace||x.name===workspace);
  if(own)selectWorkspace(own);
  else{
   if(!copy||typeof copy!=='object'||!Array.isArray(copy.browsers))throw new Error('No workspace has that id or name.');
   if(ui.workspaces.length>=32)throw new Error('This Terminal supports up to 32 workspaces.');
   const w=workspaceFromSaved({...copy,browsers:copy.browsers.filter(b=>b&&typeof b==='object')}),base=String(copy.name||workspace).slice(0,52);
   w.id=crypto.randomUUID();w.name=base;for(let n=2;ui.workspaces.some(x=>x.name===w.name);n++)w.name=base+' '+n;
   // New preview keys too: a window's merge tells its Browser windows apart by them (workspace-merge.js).
   for(const b of w.browsers)b.previewId=crypto.randomUUID();
   w.updatedAt=Date.now();delete w.lastSnapshot;
   ui.workspaces.push(w);selectWorkspace(w);
  }
  await aiSave(by,aiNotice(by,own?'switchWorkspace':'copyWorkspace',[workspaceName(own||{name:copy.name||workspace})]));return aiDescribe();
 },
};
const pageCommands=RETIS?null:installAICommands({api,signedIn:()=>!!runtime.user&&!!terminalWindow(),socket:pageSocket,run:(kind,args,by,options)=>{
 if(!Object.hasOwn(aiCommands,kind))throw new Error('This Terminal does not know that command.');
 // A Browser shown in a Retis Window answers in that window, with the same command (window-bus.js).
 const own=RELAYED.has(kind)&&args?.window?ui.browsers.find(b=>ownWindow(b)&&(b.id===args.window||retisRemote.get(b.previewId)===args.window)):null;
 if(own)return relayCommand(own,kind,args,by,options);
 // A Browser with tabs in windows of their own: the views and controls on those tabs answer there.
 const tabbed=TAB_RELAYED.has(kind)&&args?.window?ui.browsers.find(b=>b.poppedTabs&&(b.id===args.window||remoteIdOf(b.id)===args.window)):null;
 if(tabbed)return withTabWindows(tabbed,kind,args,by,options);
 // In Separate windows an AI app's Allow card shows in the front Retis Window (decision 7).
 const front=CARDS.has(kind)&&SEPARATE()?frontWindow():null;
 if(front)return relayCommand(front,kind,args,by,options);
 return aiCommands[kind](args,by,options);
},withdrawn:by=>toast(t('{0} stopped waiting, so nothing was done.',by||t('An AI app')))});
// One WebSocket per page for what it would hold open over HTTP: this window's AI commands (not a Retis Window's, which
// takes none) and its Phema windows' live rows (page-socket.js). It opens once the page is signed
// in and holds its window; until then, and while it can't open, the page uses the HTTP routes as before.
// A page served another way (a proxy's path, or an app's own scheme) keeps the HTTP routes.
if(/^https?:$/.test(location.protocol)&&!location.pathname.startsWith('/phemar-proxy/')){
 const socketPage=pageCommands?.page||newPageName();
 startPageSocket({url:()=>socketURL(location,terminalWindow()),
  hello:()=>({window:terminalWindow(),browserKey:browserKey(),page:socketPage,visible:document.visibilityState!=='hidden',commands:!!pageCommands}),
  allowed:()=>!!runtime.user&&!!terminalWindow()&&!windowHandedOver()&&terminalPresence()!=='moved',
  onCommand:command=>pageCommands?.take(command),
  // As for a 401: one ordinary request says whether the window is signed out, and signs the page out if it is.
  onSignedOut:()=>{api('/api/settings').catch(()=>{});}});
 onWindowHandedOver(()=>pageSocket()?.stop());
}

// Retis Windows (window-bus.js). The Terminal page opens them, answers them and keeps watch on which are still open;
// a Retis Window shows its one Browser, sends its changes back and runs the AI app commands that are about it.
const RELAYED=new Set(['set_parameters','show_snapshot','choose_source','capture','view_actions','view_action','controls','use_control']);
const CARDS=new Set(['confirm_spend','confirm_action','confirm_call']);
const ownBrowser=key=>ui.browsers.find(b=>b.previewId===key&&ownWindow(b));
// An AI app's command about a Browser in a Retis Window runs there; its answer comes back over the bus.
function relayCommand(b,kind,args,by,{signal,wait}={}){
  const id=crypto.randomUUID(),limit=wait||(kind==='view_action'&&args?.effect==='run'?290000:130000);
  return new Promise((resolve,reject)=>{
    let stop=()=>{};
    const finish=()=>{clearTimeout(timer);stop();signal?.removeEventListener?.('abort',abort);};
    const abort=()=>{finish();reject(new Error('The AI app stopped waiting.'));};
    const timer=setTimeout(()=>{finish();reject(new Error('That Browser window is open in its own window, which did not answer.'));},limit);
    stop=bus.on('answer',message=>{
      if(message.id!==id)return;finish();
      if(!message.ok){reject(new Error(String(message.error||'Its window could not do that.')));return;}
      const result=message.result;
      resolve(result&&typeof result==='object'&&!Array.isArray(result)&&Object.hasOwn(result,'window')?{...result,window:b.id}:result);
    });
    signal?.addEventListener?.('abort',abort,{once:true});
    bus.send('command',{id,key:b.previewId,kind,args,by});
  });
}
// Views and controls on a Browser's tabs in windows of their own answer in those windows: a list joins theirs to this
// page's, and an action this page has no such view or control for runs in the window that has it.
const TAB_RELAYED=new Set(['view_actions','view_action','controls','use_control']);
async function withTabWindows(b,kind,args,by,options){
  const there=(key,wait)=>relayCommand({id:b.id,previewId:key},kind,args,by,{...options,wait}),keys=Object.values(b.poppedTabs);
  if(kind==='view_actions'||kind==='controls'){
    const field=kind==='controls'?'panels':'views',here=await aiCommands[kind](args,by,options);
    const answers=await Promise.all(keys.map(key=>there(key,15000).catch(()=>null)));
    return {...here,[field]:[...here[field],...answers.flatMap(answer=>Array.isArray(answer?.[field])?answer[field]:[])]};
  }
  try{return await aiCommands[kind](args,by,options);}
  catch(error){for(const key of keys){try{return await there(key);}catch{}}throw error;}
}
// Where on the screen a Retis Window opens over what the canvas shows of Browser b: over `node` (a tab's panels), else
// over the Browser's frame.
function canvasPlace(b,node){
  const canvas=$('.window-canvas')?.getBoundingClientRect(),frame=b.frame||{x:0,y:0,width:720,height:520},at=node?.getBoundingClientRect?.();
  const rect=at?.width?{x:at.left,y:at.top,width:at.width,height:at.height}:{x:(canvas?.left||0)+frame.x,y:(canvas?.top||0)+frame.y,width:frame.width,height:frame.height};
  const outer=outerFrame(),left=Math.round(outer.x+rect.x),top=Math.round(outer.y+Math.max(0,outer.height-innerHeight)+rect.y);
  return `popup,width=${Math.round(Math.max(360,rect.width))},height=${Math.round(Math.max(260,rect.height))},left=${left},top=${top}`;
}
// Open this Browser in a Retis Window of its own, where it sits on the canvas now; the canvas keeps its place.
function popOut(b){
  const win=terminalWindow();if(!win||!b.previewId)return;
  // Its tabs in windows of their own come back first: its own window shows all its tabs.
  dockTabs(b);
  b.placement={open:true};
  const handle=window.open(retisURL(win,b.previewId),retisName(win,b.previewId),canvasPlace(b));
  if(!handle){b.placement=null;toast(t('Your browser blocked the window. Allow pop-ups for {0}, then try again.',location.host));return;}
  retisHandles.set(b.previewId,handle);
  // A new window has a few seconds to load and take its lock before it could be taken for closed.
  missingSince.set(b.previewId,Date.now()+8000);
  render();persist();
}
// Bring a Browser's Retis Window to the front, or open it again when it has closed.
async function showOwnWindow(b){
  const win=terminalWindow();if(!win)return;
  let handle=retisHandles.get(b.previewId);
  if(handle&&!handle.closed){if(HOST)bus.send('raise',{key:b.previewId});else handle.focus();return;}
  const open=await openRetisWindows(win);
  if(open&&!open.has(b.previewId)){if(SEPARATE()){if(!openOwnWindow(b))toast(t('Your browser blocked the window. Allow pop-ups for {0}, then try again.',location.host));else{retisOpen.add(b.previewId);render();persist();}}else popOut(b);return;}
  raiseOpen(win,b.previewId);
}
// A Retis Window that is open, but this page didn't open it, or has reloaded since. The page that opened it gets it back
// by its name; any other page gets a new blank window instead (P0), which closes again, and the window is asked to come
// forward. In the app the window comes forward when asked.
function raiseOpen(win,key){
  if(HOST){bus.send('raise',{key});return;}
  const handle=window.open('',retisName(win,key));
  let blank=true;try{blank=!handle||handle.location.href==='about:blank';}catch{blank=false;}
  if(handle&&!blank){retisHandles.set(key,handle);handle.focus();return;}
  try{handle?.close();}catch{}
  bus.send('raise',{key});
}
// A tab of a Browser's own tabbed view (layout-tabs.js) in a Retis Window of its own, offered in One window only: the
// window shows that tab of the Browser and follows the one instance this page has for it, which only this page writes;
// the page values its views set come here (tab-values) and every view reads them from that instance. The Browser goes
// on to its next tab here; the tab's place says it is in its own window. b.poppedTabs: tab id → window key.
function tabWindowsOffered(){return !RETIS&&!PHONE&&!SEPARATE()&&bus.available&&!!terminalWindow();}
function poppedTab(key){for(const b of ui.browsers)for(const [tab,k] of Object.entries(b.poppedTabs||{}))if(k===key)return {b,tab};return null;}
const tabName=(b,tab)=>[b.design?.title,b.design?.layout?.tabbedView?.tabs.find(x=>x.id===tab)?.title].filter(Boolean).map(String).join(' · ');
function popOutTab(b,tab){
  if(!tabWindowsOffered()||b.poppedTabs?.[tab]||!b.design?.layout?.tabbedView?.tabs.some(x=>x.id===tab))return;
  b.poppedTabs={...b.poppedTabs,[tab]:crypto.randomUUID()};
  if(!openTabWindow(b,b.poppedTabs[tab],document.querySelector(`[data-browser="${CSS.escape(b.id)}"] [data-tab-content]`))){undock(b,tab);toast(t('Your browser blocked the window. Allow pop-ups for {0}, then try again.',location.host));return;}
  const next=b.design.layout.tabbedView.tabs.find(x=>!b.poppedTabs[x.id]);if(next)b.layoutTabs={...b.layoutTabs,root:next.id};
  render();persist();
}
function openTabWindow(b,key,node){
  const win=terminalWindow(),handle=win?window.open(retisURL(win,key),retisName(win,key),canvasPlace(b,node)):null;if(!handle)return false;
  // A new window has a few seconds to load and take its lock before it could be taken for closed.
  retisHandles.set(key,handle);missingSince.set(key,Date.now()+8000);return true;
}
async function showTabWindow(b,tab){
  const key=b.poppedTabs?.[tab],win=terminalWindow();if(!key||!win)return;
  const handle=retisHandles.get(key);
  if(handle&&!handle.closed){if(HOST)bus.send('raise',{key});else handle.focus();return;}
  const open=await openRetisWindows(win);
  if(open&&!open.has(key)){if(!openTabWindow(b,key))toast(t('Your browser blocked the window. Allow pop-ups for {0}, then try again.',location.host));return;}
  raiseOpen(win,key);
}
// The tab is no longer in a window of its own (its window closed, or is closing).
function undock(b,tab){
  const key=b.poppedTabs?.[tab];if(!key)return;
  const rest={...b.poppedTabs};delete rest[tab];b.poppedTabs=Object.keys(rest).length?rest:undefined;
  retisHandles.delete(key);missingSince.delete(key);tabRemote.delete(key);dockedTabs.set(key,b.id);
}
function dockTabs(b){for(const [tab,key] of Object.entries(b.poppedTabs||{})){undock(b,tab);bus.send('close',{key});}}
// Back into its Browser, which shows it; its window closes.
function dockTab(b,tab){
  const key=b.poppedTabs?.[tab];if(!key)return;
  undock(b,tab);bus.send('close',{key});
  b.layoutTabs={...b.layoutTabs,root:tab};ui.activeId=b.id;b.z=++topZ;render();persist();
}
// Put a Browser back in this window's canvas; its Retis Window closes.
function bringBack(b){
  b.placement=null;retisHandles.delete(b.previewId);missingSince.delete(b.previewId);
  takeBack(b);
  ui.activeId=b.id;b.z=++topZ;render();persist();
}
// Which Retis Windows are still open: one whose lock stays free comes back into the canvas, and one whose Browser is
// no longer open here (closed, or in another workspace) is asked to close.
async function watchRetisWindows(){
  const win=terminalWindow();if(!win||sessionTransition||windowHandedOver())return;
  const open=await openRetisWindows(win);if(!open)return;
  const own=ui.browsers.filter(ownWindow),tabs=SEPARATE()?[]:ui.browsers.flatMap(b=>Object.values(b.poppedTabs||{})),keys=[...own.map(b=>b.previewId),...tabs];
  for(const key of open)if(!keys.includes(key)&&!choosing.has(key))bus.send('close',{key});
  // A tab in a window of its own follows this page's instance for its Browser: a new one once this page reloads.
  for(const b of ui.browsers){const remote=remoteIdOf(b.id);if(remote)for(const key of Object.values(b.poppedTabs||{}))if(open.has(key)&&tabRemote.get(key)!==remote)bus.send('tab-instance',{key,remoteId:remote});}
  for(const [key,at] of choosing)if(!open.has(key)&&Date.now()-at>8000){choosing.delete(key);chooserAt.delete(key);}
  if(SEPARATE()){
    if(ui.browsers.some(b=>b.poppedTabs)){ui.browsers.forEach(dockTabs);persist();}
    // A window the person closed with its × takes its Phema out of the workspace, into Recently closed (decision 4).
    // Its lock stays free for 2 s first, so a reload isn't a close; a quit takes this page too, which then removes
    // nothing, and the windows come back with Restore (decision 3).
    for(const key of open){seenOpen.add(key);closingByUs.delete(key);}
    // Watched: windows seen open, and those this page opened, whose handle also says when they closed.
    const watched=keys.filter(key=>(seenOpen.has(key)||retisHandles.has(key))&&!closingByUs.has(key));
    const gone=closedWindows({known:watched,alive:open,missing:missingSince,now:Date.now(),startedAt:retisStarted}).filter(stillGone);
    for(const key of watched)if(!gone.includes(key)&&!open.has(key)&&retisHandles.get(key)?.closed===true){gone.push(key);missingSince.delete(key);}
    for(const key of gone){seenOpen.delete(key);const b=ownBrowser(key);if(b)closeToRecent(b);}
    const shown=[...retisOpen].sort().join(),now=[...open].sort().join();
    retisOpen=open;if(shown!==now||gone.length)render();
    return;
  }
  const back=closedWindows({known:keys,alive:open,missing:missingSince,now:Date.now(),startedAt:retisStarted}).filter(stillGone);
  if(!back.length)return;
  const names=[];
  for(const b of own)if(back.includes(b.previewId)){b.placement=null;retisHandles.delete(b.previewId);names.push(String(b.design?.title||'Browser'));}
  for(const key of back){const popped=poppedTab(key);if(popped){undock(popped.b,popped.tab);names.push(tabName(popped.b,popped.tab));}}
  render();persist();
  toast(t('Back in this window: {0}.',names.join(', ')));
}
// Whether a window whose lock is free is gone: a window this page opened is gone only when its handle says so; it may
// still be loading its page, which takes its lock only then (Alvin, 2026-12-01: windows "close themselves").
function stillGone(key){const handle=retisHandles.get(key);let open=false;try{open=!!handle&&handle.closed===false;}catch{}return !open;}
// A Retis Window closes itself (a script opened it, so it may); one the browser keeps open says why instead.
function closeRetis(){
  window.close();
  setTimeout(()=>{if(!window.closed){ui.browsers=[];render();}},400);
}
// Unsaved work (Alvin, 2026-12-06): before a window closes or the app quits, every window is asked, and anything unsaved
// is offered Save, Don't Save or Cancel. Each view says for itself what is unsaved and how to save it; this only gathers.
let lastUnsaved='';
unsavedWork=createUnsavedWork({
  titleOf:root=>{const node=root.closest?.('[data-browser]'),b=node?ui.browsers.find(x=>x.id===node.dataset.browser):RETIS?ui.browsers[0]:null;if(!b)return '';
    // Words, not a message to draw: the close prompt and close_window's answer show it as it is.
    const name=windowName(b);return scopedTranslate(node||root,name.uiMessage,...name.args);},
  // Only the Terminal page saves the workspace.
  workspace:()=>{
    if(RETIS||windowHandedOver())return null;
    if(workspaceSave)return {state:'saving',what:'',save:async()=>{try{await workspaceSave;}catch{}return !ui.storageError;}};
    if(runtime.user&&ui.storageError)return {state:'failed',what:ui.storageError,save:()=>persist()};
    return null;
  },
  // A Retis Window tells the Terminal page what it holds, whenever that changes.
  // What its views keep goes with it, apart: the Terminal page asks about it before a close removes this Phema.
  onChange:()=>{if(!RETIS)return;const items=unsavedWork.local(),keeps=unsavedWork.kept(),text=JSON.stringify([items,keeps]);if(text===lastUnsaved)return;lastUnsaved=text;bus.send('unsaved',{key:retisKey,items,keeps});},
  ignore:dialog=>dialog.hasAttribute('data-unsaved-ignore'),
  // A popped-out Phema's own window is open while its placement says so; with every Phema in a window, the lock says.
  stillOpen:key=>!!poppedTab(key)||!!ownBrowser(key)&&(!SEPARATE()||retisOpen.has(key)),
});
// In a browser, leaving the page with unsaved work asks first (the browser's own box); the app asks with Save instead.
guardLeaving(unsavedWork,{host:HOST,skip:()=>windowHandedOver()});
/** What closing one Browser removes: what its views here keep in their window, or what its Retis Window reported. */
function browserKeeps(b){
  const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);
  return [...(node?unsavedWork.kept({within:node}):[]),...(ownWindow(b)?unsavedWork.remoteKeepsOf(b.previewId):[])];
}
/** The unsaved work of one Browser: its views here, or what its Retis Window reported. */
function browserUnsaved(b){
  const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);
  return [...(node?unsavedWork.local({within:node}):[]),...(ownWindow(b)?unsavedWork.remoteOf(b.previewId):[]),...Object.values(b.poppedTabs||{}).flatMap(key=>unsavedWork.remoteOf(key))];
}
// The Retis Terminal app asks before it closes a window or quits (retisHost v2, RetisTerminal.swift): what is unsaved
// (this window's own, or every window's from the Terminal page), then Save for the ones the person chose.
if(HOST&&typeof HOST.closing==='function')HOST.closing(async request=>{
  const step=request?.step;
  if(step==='list'){
    // A workspace save on its way usually lands in a moment; wait for it before asking about it.
    if(workspaceSave)await Promise.race([workspaceSave.catch(()=>{}),new Promise(resolve=>setTimeout(resolve,5000))]);
    const items=request.scope==='self'||RETIS?unsavedWork.local():unsavedWork.items();
    // What its views keep, when closing this window takes its Phema out of the workspace: a Phema's own window in
    // Separate windows (in One window it goes back onto the canvas). Quitting keeps every window, so it asks nothing
    // about it. An app from before this leaves the 'keeps' items out.
    const removes=RETIS&&!PANEL&&request.scope==='self'&&request.quitting!==true&&layoutMode()==='separate'&&!ui.browsers[0]?.soloTab;
    return {items:removes?[...items,...unsavedWork.kept()]:items};
  }
  if(step==='save')return {results:await unsavedWork.save((Array.isArray(request.ids)?request.ids:[]).map(String).slice(0,100),{saveRemote:saveInWindow})};
  // "Open it": the window that holds the item comes forward.
  if(step==='show'){const key=/^retis:([A-Za-z0-9_-]{1,80}):/.exec(String(request.id||''))?.[1];if(key&&!RETIS)bus.send('raise',{key});else HOST.raise();return {};}
  return null;
});
if(RETIS){
  let leaderTimer=0,sentRemote=null;
  // The Terminal page asks this window to save what it reported (its Close, or the app quitting).
  bus.on('save-unsaved',async({id,key,ids})=>{
    if(key!==retisKey||typeof id!=='string'||!Array.isArray(ids))return;
    const results=await unsavedWork.save(ids.map(String).slice(0,50));
    bus.send('unsaved-saved',{id,results:results.map(({id,saved,reason})=>({id,saved:saved===true,reason:String(reason||'')}))});
  });
  const hello=()=>{const b=ui.browsers[0];sentRemote=b?remoteIdOf(b.id):null;bus.send('hello',{key:retisKey,remoteId:sentRemote});};
  // A tab in a window of its own follows the instance the Terminal page has for its Browser now (a new one after it reloads).
  bus.on('tab-instance',({key,remoteId})=>{const b=ui.browsers[0];if(key!==retisKey||!b?.soloTab||typeof remoteId!=='string')return;if(b.follows!==remoteId){b.follows=remoteId;syncHere(ui.browsers);}hello();});
  bus.on('close',({key,keep})=>{if(key!==retisKey)return;if(keep&&ui.browsers[0])releaseBrowser(ui.browsers[0].id);closeRetis();});
  const toFront=()=>{if(HOST)HOST.raise();else window.focus();};
  bus.on('raise',({key})=>{if(key===retisKey)toFront();});
  // The Terminal page went away: it comes back within a few seconds when it only reloaded; otherwise this window closes too.
  bus.on('leader-gone',()=>{clearTimeout(leaderTimer);leaderTimer=setTimeout(closeRetis,8000);});
  bus.on('leader-here',()=>{clearTimeout(leaderTimer);hello();persist();lastUnsaved='';unsavedWork.changed();});
  // Theme, language and display settings changed in the Terminal window: this window draws itself again with them.
  bus.on('settings-changed',message=>{if(message.except!==retisKey)location.reload();});
  // Settings and Command reference open in the front Retis Window (decision 7, 2026-12-01).
  bus.on('dialog',({key,kind,tab})=>{
    if(key!==retisKey)return;toFront();
    if(kind==='settings'){ui.settingsTab=['workspace','sources','connections','runs','ai','plaza'].includes(tab)?tab:'workspace';openModal('settings');}
    else if(kind==='help')openModal('help');
  });
  // Tile windows: a Retis Window places itself (a page may move the window a script opened for it, P0).
  // An AI app's place (`id`) hears back where the window is a moment later, since a browser may ignore the move
  // without a word.
  bus.on('place',({key,rect,id})=>{
    if(key!==retisKey||!rect)return;
    if(HOST)HOST.place(rect);else try{moveTo(rect.x,rect.y);resizeTo(rect.width,rect.height);}catch{}
    if(typeof id==='string')setTimeout(()=>{
      const at=outerFrame();
      reportPlace().catch(()=>{}).finally(()=>bus.send('placed',{id,key:retisKey,at:{x:at.x,y:at.y,width:at.width,height:at.height}}));
    },400);
  });
  bus.on('adopted',({key})=>{if(key===retisKey)adopted=true;});
  // Where this window is and on which screen, for the Terminal page to keep as its Browser's place (P3, P4).
  let lastPlace='',details=null;
  const reportPlace=async()=>{
    let s=globalThis.screen,label='',primary=false;
    if(HOST){if(!HOST.frame||!HOST.screen)return;s=HOST.screen;label=String(s.label||'');primary=!!s.isPrimary;}
    else try{
      if(!details&&typeof getScreenDetails==='function'&&(await navigator.permissions.query({name:'window-management'})).state==='granted')details=await getScreenDetails();
      if(details?.currentScreen){s=details.currentScreen;label=String(s.label||'');primary=!!s.isPrimary;}
    }catch{}
    const at=outerFrame(),availLeft=s.availLeft??0,availTop=s.availTop??0,width=s.availWidth||s.width,height=s.availHeight||s.height;
    const placement={open:true,screen:{label,left:s.left??availLeft,top:s.top??availTop,width:s.width,height:s.height,primary,scale:s.devicePixelRatio||devicePixelRatio||1},
      rect:{x:Math.round(at.x-availLeft),y:Math.round(at.y-availTop),width:Math.round(at.width),height:Math.round(at.height)},
      state:at.width>=width-2&&at.height>=height-2?'maximized':'normal',at:{x:at.x,y:at.y}};
    const text=JSON.stringify(placement);if(text===lastPlace||!ui.browsers.length)return;lastPlace=text;
    bus.send('moved',{key:retisKey,placement});
  };
  setInterval(()=>{reportPlace().catch(()=>{});},1000);
  if(HOST)HOST.on(event=>{if(event?.type==='frame')reportPlace().catch(()=>{});});
  addEventListener('resize',()=>setTimeout(()=>reportPlace().catch(()=>{}),300));
  addEventListener('blur',()=>reportPlace().catch(()=>{}));
  // Which Retis Window is in front, for the dialogs and AI cards the toolbar sends here.
  const focused=()=>bus.send('focused',{key:retisKey});
  addEventListener('focus',focused);if(document.hasFocus())focused();
  // A setting saved here reaches the Terminal page, which applies it and has the other windows draw again.
  let savedTimer=0;
  const saved=()=>{clearTimeout(savedTimer);savedTimer=setTimeout(()=>bus.send('settings-saved',{key:retisKey}),500);};
  document.addEventListener('connected:settings',saved);
  document.addEventListener('submit',event=>{if(event.target.closest?.('dialog'))setTimeout(saved,800);});
  new MutationObserver(saved).observe(document.documentElement,{attributes:true,attributeFilter:['lang','data-theme','data-theme-preference','data-theme-palette','style']});
  // A language picked while the window is open renames it at once, as its header does.
  document.addEventListener('ui-language:changed',()=>applyRetisTitle());
  // The Terminal window's name is in this window's title: a name saved here (Settings in a window of its own) reaches the
  // Terminal page, and one saved there reaches this window.
  document.addEventListener('session-name:saved',()=>{applyRetisTitle();saved();});
  bus.on('window-name',({name})=>{
    if(typeof name!=='string'||!runtime.settings||name===sessionName())return;
    runtime.settings.preferences={...runtime.settings.preferences,sessionName:name};applyRetisTitle();
  });
  bus.on('command',async({id,key,kind,args,by})=>{
    if(key!==retisKey||typeof id!=='string')return;
    let answer;
    try{
      if(!Object.hasOwn(aiCommands,kind)||(!RELAYED.has(kind)&&!CARDS.has(kind)))throw new Error('This Terminal does not know that command.');
      answer={ok:true,result:await aiCommands[kind]({...(args&&typeof args==='object'?args:{}),window:ui.browsers[0]?.id},by)};
    }catch(error){answer={ok:false,error:String(error?.message||error)};}
    bus.send('answer',{id,...answer});
  });
  if(CHOOSE&&!ui.browsers.length&&runtime.user)setTimeout(()=>openModal('consultant'),0);
  if(PANEL){
    document.documentElement.dataset.panelWindow='settings';
    const tab=pageParams.get('tab');
    ui.settingsTab=['workspace','sources','connections','runs','ai','plaza'].includes(tab)?tab:'workspace';
    setTimeout(()=>openModal('settings'),0);
  }
  if(!await retisHeld){bus.send('raise',{key:retisKey});toast(t('This Phema is already open in another window.'));closeRetis();}
  else{
    hello();
    // The Browser's process starts after the first draw; the Terminal page learns its id for AI apps' reads.
    setInterval(()=>{const b=ui.browsers[0],remote=b?remoteIdOf(b.id):null;if(remote!==sentRemote)hello();},2000);
  }
}else{
  // What each Retis Window reports it holds unsaved, and Save there when the person chooses it.
  bus.on('unsaved',({key,items,keeps})=>{if(!windowHandedOver()&&(ownBrowser(key)||poppedTab(key)))unsavedWork.setRemote(key,items,keeps);});
  saveInWindow=(key,ids)=>new Promise(resolve=>{
    const id=crypto.randomUUID();let stop=()=>{};
    // A view's own save may take a while (its own 60 s limit); a window that doesn't answer saved nothing.
    const timer=setTimeout(()=>{stop();resolve([]);},65000);
    stop=bus.on('unsaved-saved',message=>{if(message.id!==id)return;clearTimeout(timer);stop();resolve(Array.isArray(message.results)?message.results:[]);});
    bus.send('save-unsaved',{id,key,ids});
  });
  bus.on('want',({key})=>{
    // A tab in a window of its own: its Browser as this page has it, the tab, and the instance to follow.
    const popped=windowHandedOver()?null:poppedTab(key);
    if(popped){captureWorkspace();const w=currentWorkspace();bus.send('browser',{key,workspaceId:w.id,snapshot:workspaceSnapshot(w).browsers[ui.browsers.indexOf(popped.b)],remoteId:remoteIdOf(popped.b.id),tab:popped.tab});return;}
    const b=windowHandedOver()?null:ownBrowser(key);if(!b)return;
    captureWorkspace();const w=currentWorkspace();
    bus.send('browser',{key,workspaceId:w.id,snapshot:workspaceSnapshot(w).browsers[ui.browsers.indexOf(b)],remoteId:handoff.get(key)||null});
  });
  bus.on('hello',({key,remoteId})=>{
    if(poppedTab(key)){tabRemote.set(key,remoteId);return;}
    if(!ownBrowser(key)||typeof remoteId!=='string')return;
    retisRemote.set(key,remoteId);
    // The window took the instance handed to it, or started its own: then the one handed over stops.
    const given=handoff.get(key);
    if(given){handoff.delete(key);if(given!==remoteId)api('/api/instances/'+encodeURIComponent(given),{method:'DELETE'}).catch(()=>{});}
  });
  // A Retis Window's change to its Browser (parameters, splits, tabs, source, edits) is saved with the workspace here.
  bus.on('patch',({key,snapshot,remoteId,create})=>{
    if(windowHandedOver())return;
    if(create&&!ownBrowser(key)&&SEPARATE()){addChosen(key,snapshot,remoteId);return;}
    const b=ownBrowser(key),next=b?normalizedBrowser(snapshot):null;if(!next)return;
    if(typeof remoteId==='string')retisRemote.set(key,remoteId);
    const fresh=workspaceFromSaved({id:ui.workspaceId,name:'',browsers:[next],activeIndex:0}).browsers[0];
    const named=()=>b.design?.title+'|'+browserSymbol(b),shown=named();
    Object.assign(b,fresh,{id:b.id,frame:b.frame,z:b.z,placement:b.placement,previewId:b.previewId});b.ticker=browserSymbol(b);
    if(named()!==shown)render();else persist();
  });
  bus.on('bring-back',({key})=>{const b=ownBrowser(key);if(b){bringBack(b);return;}const popped=poppedTab(key);if(popped)dockTab(popped.b,popped.tab);});
  // The page values a tab in a window of its own sets: this page alone writes its Browser's, merging them with the
  // others, and answers once they are saved. A change sent just before the tab came back still lands.
  bus.on('tab-values',async({id,key,values})=>{
    if(typeof id!=='string'||!values||typeof values!=='object'||Array.isArray(values)||windowHandedOver())return;
    const b=poppedTab(key)?.b||ui.browsers.find(x=>x.id===dockedTabs.get(key));
    try{await setBrowserParameters(b?.id,values);bus.send('tab-values-taken',{id,ok:true,values:b.parameterValues||{}});}
    catch(error){bus.send('tab-values-taken',{id,ok:false,error:String(error?.message||error),...(error?.refused?{refused:error.refused,values:b?.parameterValues||{}}:{})});}
  });
  // A role workspace chosen in a Retis Window opens here, as a new workspace; checked again as the chooser checked it.
  bus.on('open-template',({id,template,bundles})=>{
    if(windowHandedOver()||typeof id!=='string'||id.length>64)return;
    const checked=workspaceTemplate(template);if(!checked)return;
    bus.send('open-template-taken',{id});
    const valid=(Array.isArray(bundles)?bundles:[]).slice(0,1).flatMap(bundle=>{try{return [validateUIBundle(bundle)];}catch{return [];}});
    openTemplateWorkspace({template:checked,bundles:valid}).catch(error=>toast(t('The role workspace could not open: {0}',String(error?.message||error))));
  });
  // The Retis Window's own Close: the Phema closes, as Close does on the canvas, into Recently closed.
  bus.on('close-phema',({key})=>{
    const b=ownBrowser(key);if(!b)return;
    closeToRecent(b);
    render();
  });
  bus.send('leader-here');
  // A page that gave this window to its small toolbar no longer speaks for it.
  addEventListener('pagehide',()=>{if(!windowHandedOver())bus.send('leader-gone');});
  bus.on('focused',({key})=>{if(ui.browsers.some(b=>b.previewId===key))frontKey=key;});
  // Where a Retis Window is, on which screen: kept as its Browser's place, unless it is still where this page put it
  // away from its own missing screen.
  let placeTimer=0;const movedKeys=new Set();
  bus.on('moved',({key,placement})=>{
    if(windowHandedOver())return;
    const b=ownBrowser(key);if(!b||!placement)return;
    const fit=fitOnce.get(key),r=placement.rect;
    if(fit&&placement.at&&r){
      fitOnce.delete(key);
      // Where it opened, give or take its title bar: its frame is set right. Anywhere else, the person moved it first.
      const off=[r.width-fit.width,r.height-fit.height,placement.at.x-fit.x,placement.at.y-fit.y];
      if(off.some(d=>Math.abs(d)>2)&&Math.abs(off[0])<=2&&Math.abs(off[2])<=2&&Math.abs(off[3])<=48&&Math.abs(off[1])<=80){bus.send('place',{key,rect:fit});return;}
    }
    const expected=expectPlace.get(key);
    if(expected&&placement.at&&Math.abs(placement.at.x-expected.left)<=8&&Math.abs(placement.at.y-expected.top)<=48)return;
    expectPlace.delete(key);awayFrom.delete(key);
    // A New window that chose a Phema with a last size: that size where it is, inside its screen.
    const size=sizeOnReport.get(key),at=placement.at;
    if(size&&at&&r){
      sizeOnReport.delete(key);
      const on=matchScreen(placement.screen)||thisScreen(),width=Math.min(size.width,on.availWidth),height=Math.min(size.height,on.availHeight);
      const rect={x:Math.round(Math.min(Math.max(at.x,on.availLeft),on.availLeft+on.availWidth-width)),y:Math.round(Math.min(Math.max(at.y,on.availTop),on.availTop+on.availHeight-height)),width:Math.round(width),height:Math.round(height)};
      if([rect.x-at.x,rect.y-at.y,rect.width-r.width,rect.height-r.height].some(d=>Math.abs(d)>2)){untouched.set(key,rect);bus.send('place',{key,rect});return;}
    }
    // Still where the Terminal put it, or moved or resized by the person, which ends that.
    const mine=untouched.get(key);
    if(mine==='first'&&at&&r)untouched.set(key,{x:at.x,y:at.y,width:r.width,height:r.height});
    else if(mine&&mine!=='first'&&(!at||!r||[at.x-mine.x,at.y-mine.y,r.width-mine.width,r.height-mine.height].some(d=>Math.abs(d)>2)))untouched.delete(key);
    const kept=normalizedBrowser({command:'CONTENT',previewId:key,placement:{...placement,open:true}})?.placement;
    if(!kept)return;
    b.placement=kept;if(!untouched.has(key))movedKeys.add(key);
    // The place it was moved or resized to is also where its Phema's next new window opens (placeKeptOwn).
    clearTimeout(placeTimer);placeTimer=setTimeout(()=>{persist();if(SEPARATE())refreshMap();
      for(const moved of movedKeys){const x=ownBrowser(moved);if(x)rememberOwnPlace(x);}movedKeys.clear();},600);
  });
  bus.on('settings-saved',({key})=>{if(!windowHandedOver())settingsSavedIn(key).catch(()=>{});});
  // Theme, language and display settings the Retis Windows draw with: when this page applies a change, they redraw.
  let drawnWith='',settingsTimer=0;
  const drawing=()=>JSON.stringify([...['lang','data-theme','data-theme-preference','data-theme-palette','style'].map(name=>document.documentElement.getAttribute(name)),
    ...['displayTimezone','specifiedTimezone','displayFormat','marketAppearance'].map(name=>runtime.settings?.preferences?.[name]??null)]);
  const settingsChanged=()=>{clearTimeout(settingsTimer);settingsTimer=setTimeout(()=>{const now=drawing();if(now!==drawnWith){drawnWith=now;
    // The Retis Window that saved the change already shows it.
    bus.send('settings-changed',settingsOrigin&&Date.now()<settingsOrigin.until?{except:settingsOrigin.key}:{});}},300);};
  drawnWith=drawing();
  let named=sessionName();
  document.addEventListener('session-name:applied',()=>{const name=sessionName();if(name!==named){named=name;bus.send('window-name',{name});}});
  new MutationObserver(settingsChanged).observe(document.documentElement,{attributes:true,attributeFilter:['lang','data-theme','data-theme-preference','data-theme-palette','style']});
  document.addEventListener('connected:settings',settingsChanged);
  setInterval(()=>{watchRetisWindows().catch(error=>console.warn('Retis Windows:',error));},1000);
}

// An agent's workspace entry is one effect-free read with no inputs, so opening it is
// the request for it: run it now and open the workspace it returns. If that fails, the
// entry opens as declared, with its own button.
async function openedEntry(detail){
 const entry={phema:detail.phema,source_mode:detail.sourceMode};
 if(!workspaceEntryReference(entry))return detail;
 const clear=openingIndicator(t,'Opening workspace…');
 try{return {...detail,...await resolveWorkspaceEntry({entry,request:api,toEntry:phemaToEntry,workspaceId:currentWorkspace().id,text:t})};}
 catch(error){toast(error.message);return detail;}
 finally{clear();}
}

// Generic owner result handoff. Mount authorization still runs on the server.
document.addEventListener('phemacast:open-result',async event=>{
 try{
  let {phema,sourceMode}=event.detail||{};
  if(!phema||!['parameters','snapshot'].includes(sourceMode))throw new Error(t('Resolved owner Phema required.'));
  ({phema,sourceMode}=await openedEntry({phema,sourceMode}));
  const next=phemaToEntry(phema),browser=openWorkspacePhema(next);
  browser.customLayout=toComposableEntry(normalizeLayoutEntry(next));
  browser.design=bindLayoutEntry(browser.customLayout,browser.command).dbl;
  // A Phemar's already-resolved inert snapshot remains explicitly labeled.
  // Browser-capture snapshot mode is a separate server-backed selection.
  browser.sourceMode=sourceMode;browser.contentSnapshotId=null;
  render();if(!await persist())toast(ui.storageError);
 }catch(error){toast(error.message);}
});

// What Send feedback shows, and sends only if the viewer leaves it ticked: this Terminal's version and language, its
// Plaza's host (never the address, which can carry a credential) and the front window's Phema, named as that window
// shows it (its language, with the Phema's own words).
function feedbackFacts(){
 let host='';try{host=new URL(runtime.plaza?.url||'').host;}catch{}
 const front=active(),title=String(front?.design?.title||''),node=front&&document.querySelector(`[data-browser="${CSS.escape(front.id)}"]`);
 return {terminal_version:String(runtime.version||''),language:document.documentElement.lang||'en',plaza_host:host,phema_name:title&&node?scopedTranslate(node,title):title};
}
// Role workspaces: the workspace templates the App Consultant publishes (phemacast.core.workspace_template), listed
// where workspaces are opened. Opening one makes a new workspace the person owns: the template's pages open through the
// App Consultant's own selection, as Open in New Data Browser would, and the pages of one tab share one link group.
// The Terminal chooses no role or page itself; it keeps the list only while this page is open.
const roleWorkspaces={state:'idle',items:[],error:'',started:0,loadedAt:0,timer:null,read:null};
const ROLE_LIST_SECONDS=60;
// How long the list is waited for before it says it could not load, with Retry (walk 6d, 2026-12-15: a read that never
// ended counted 「正在載入角色工作區… 12 秒」 on, and no new read could start).
const ROLE_LIST_WAIT_SECONDS=20;
// The App Consultant's workspace entry on this Plaza, resolved: its selector is where the templates are listed and opened.
async function appConsultantEntry(request=api){
  const value=await request('/api/agent-workspaces');
  if(!Array.isArray(value?.entries))throw new Error(t('Workspace discovery returned an invalid response.'));
  const matches=value.entries.filter(e=>typeof e?.name==='string'&&e.name.trim().toLocaleLowerCase()==='app consultant'&&e.source_mode==='parameters'&&e.phema);
  if(matches.length!==1)throw new Error(matches.length?t('More than one matching owner entry is available. Choose it in Agent workspaces.'):'App Consultant: '+t('No accessible owner entry is available.'));
  return resolveWorkspaceEntry({entry:matches[0],request,toEntry:phemaToEntry,workspaceId:currentWorkspace().id,text:t});
}
const roleText=(item,text)=>resolveUIMessage(item.bundles||[],currentLocale(),text,(_locale,key)=>key);
function roleWorkspacesHTML(){
  const {state,items,error,started}=roleWorkspaces;
  const heading=uiHTML`<div class="section-label">ROLE WORKSPACES <span>${items.length||''}</span></div>`;
  if(state==='loading'&&!items.length)return heading+uiHTML`<p class="role-workspaces-status" role="status">${label('Loading role workspaces…')} <small data-role-elapsed>${label('{0} s',String(Math.max(0,Math.round((Date.now()-started)/1000))))}</small></p>`;
  if(state==='error'&&!items.length)return heading+uiHTML`<p class="role-workspaces-status" role="alert">${label('Role workspaces could not load: {0}',error)} <button class="button subtle" data-action="reload-role-workspaces">Retry</button></p>`;
  if(!items.length)return state==='ready'?heading+uiHTML`<p class="role-workspaces-status">No role workspaces are published on this Plaza.</p>`:'';
  return heading+uiHTML`<div class="workspace-list role-workspace-list" aria-label="Role workspaces">${items.map(item=>{const name=roleText(item,item.template.name),tabs=item.template.tabs.map(tab=>roleText(item,tab.name)).join(' · ');
    return uiHTML`<div class="workspace-entry role-workspace-entry"><button class="workspace-load" data-action="open-role-workspace" data-template-key="${esc(item.key)}" ${attribute('aria-label','Open the {0} workspace',name)} title="${esc(roleText(item,item.description))}">${icon('layers')}<span class="workspace-entry-text"><strong>${esc(name)}</strong><small>${esc(tabs)}</small></span>${icon('plus')}</button></div>`;}).join('')}</div>`;
}
function drawRoleWorkspaces(){const node=document.getElementById('role-workspaces');if(node)node.innerHTML=roleWorkspacesHTML();}
// Closing Workspaces stops its read and its seconds; opening it again reads anew.
function stopRoleWorkspaces(){
  clearInterval(roleWorkspaces.timer);roleWorkspaces.timer=null;
  const read=roleWorkspaces.read;if(!read)return;
  roleWorkspaces.read=null;read.abort();
  if(roleWorkspaces.state==='loading')roleWorkspaces.state=roleWorkspaces.loadedAt?'ready':'idle';
}
// Read again each time Workspaces opens (at most once a minute); the last list stays shown while it is read. A read
// that takes longer than ROLE_LIST_WAIT_SECONDS ends with the could-not-load line and Retry.
async function loadRoleWorkspaces({force=false}={}){
  if(roleWorkspaces.state==='loading'||(!force&&roleWorkspaces.state==='ready'&&Date.now()-roleWorkspaces.loadedAt<ROLE_LIST_SECONDS*1000))return;
  stopRoleWorkspaces();
  const read=new AbortController(),request=(path,options={})=>api(path,{...options,signal:read.signal});
  Object.assign(roleWorkspaces,{state:'loading',error:'',started:Date.now(),read});drawRoleWorkspaces();
  roleWorkspaces.timer=setInterval(()=>{const node=document.querySelector('[data-role-elapsed]');
    if(node)node.innerHTML=label('{0} s',String(Math.round((Date.now()-roleWorkspaces.started)/1000)));},1000);
  let late;
  const deadline=new Promise((_,reject)=>{late=setTimeout(()=>{reject(new Error(t('The App Consultant did not answer within {0} s.',String(ROLE_LIST_WAIT_SECONDS))));read.abort();},ROLE_LIST_WAIT_SECONDS*1000);});
  try{
    const items=await Promise.race([(async()=>{
      const detail=await appConsultantEntry(request);
      return readWorkspaceTemplates({phema:detail.phema,request,toEntry:phemaToEntry,workspaceId:currentWorkspace().id,locale:currentLocale()});
    })(),deadline]);
    if(roleWorkspaces.read!==read)return;  // closed meanwhile: what it read is not shown
    Object.assign(roleWorkspaces,{items,state:'ready',loadedAt:Date.now()});
  }catch(error){
    if(roleWorkspaces.read!==read)return;
    Object.assign(roleWorkspaces,{state:'error',error:String(error.message||error)});console.warn('Role workspaces:',error.message);
  }
  finally{
    clearTimeout(late);
    if(roleWorkspaces.read===read){roleWorkspaces.read=null;clearInterval(roleWorkspaces.timer);roleWorkspaces.timer=null;drawRoleWorkspaces();}
  }
}
// New Data Browser: a chosen workspace template opens as a new workspace; any other Phema opens as before. A Retis
// Window shows one Phema, so there the Terminal page opens the workspace and the window closes (12-09: in Separate
// windows every page of a role workspace opened into the chooser window in turn, and only the last one stayed).
async function openChosenPhema(args){
  const found=args?.sourceMode==='parameters'?templateIn(args.phema):null;
  if(!found)return openSelectedPhema(args);
  if(!RETIS)return openTemplateWorkspace({...found,key:args.selectionKey||null});
  const id=crypto.randomUUID();
  const taken=await bus.request('open-template',{id,template:found.template,bundles:found.bundles},'open-template-taken',
    {match:message=>message.id===id,timeoutMs:3000});
  if(!taken){toast(t('The role workspace could not open: {0}',t('The Terminal window did not answer.')));return;}
  if(!ui.browsers.length)closeRetis();
}
// The tiles with a short last row widened to fill it, so no corner of the new workspace is left empty.
function filledRows(tiles,bounds){
  if(tiles.length<2)return tiles;
  const top=tiles.at(-1).y,last=tiles.filter(tile=>tile.y===top),columns=tiles.filter(tile=>tile.y===tiles[0].y).length;
  if(last.length>=columns)return tiles;
  const gap=12,width=(bounds.width-gap*(last.length-1))/last.length;
  last.forEach((tile,index)=>Object.assign(tile,{x:index*(width+gap),width}));
  return tiles;
}
async function openTemplateWorkspace({template,bundles=[]}){
  if(ui.workspaces.length>=32){toast(t('This Terminal supports up to 32 workspaces.'));return;}
  const item={bundles},base=roleText(item,template.name).trim().slice(0,56)||template.name.slice(0,56);
  const clear=openingIndicator(t,'Opening workspace…');let opened;
  try{
    const plaza=(()=>{try{return new URL(runtime.plaza.url).host;}catch{return 'Plaza';}})();
    clear.say('Finding {0} on {1}…','App Consultant',plaza);
    const detail=await appConsultantEntry();
    opened=await openWorkspaceTemplate({phema:detail.phema,request:api,toEntry:phemaToEntry,workspaceId:currentWorkspace().id,template,
      onProgress:({index,total})=>clear.say('Reading {0} from {1} ({2} of {3})…',base,'App Consultant',String(index),String(total))});
  }catch(error){toast(t('The role workspace could not open: {0}',error.message));return;}
  finally{clear();}
  const total=opened.tabs.reduce((n,tab)=>n+tab.phemas.length,0);
  if(!total){toast(t('None of its Phemas is available to this account.'));return;}
  // A new workspace of the person's own, named after the template (a number added when the name is taken).
  captureWorkspace();let name=base;
  for(let n=2;ui.workspaces.some(w=>w.name===name);n++)name=base.slice(0,52)+' '+n;
  const w={id:crypto.randomUUID(),name,updatedAt:Date.now(),browsers:[],activeId:null,focus:false,arrange:false,terminalDraft:''};
  ui.workspaces.push(w);if(ui.modal)closeModal();selectWorkspace(w);render();
  // Each page opens straight into its own tile, tab after tab; a tab's pages join that tab's link group.
  const tiles=filledRows(tileFrames(total,canvasBounds()),canvasBounds());let index=0;
  for(const [number,tab] of opened.tabs.entries()){
    const group=LINK_GROUPS[number]||null;
    for(const {phema,key} of tab.phemas){
      if(currentWorkspace()!==w)return;  // the viewer moved to another workspace meanwhile
      await openSelectedPhema({phema,sourceMode:'parameters',target:'new',frame:tiles[index++],selectionKey:key});
      const b=active();if(b&&group)joinGroup(b,group);
    }
  }
  const first=w.browsers[0];
  if(first&&currentWorkspace()===w){ui.activeId=first.id;first.z=++topZ;ui.focus=false;render();}
  if(!await persist())toast(ui.storageError);
  if(opened.skipped.length)toast(t('{0} of its pages are not available to this account.',String(opened.skipped.length)));
}
// The generic selector returns only an explicitly chosen, owner-resolved Phema.
// `settings`: what a page saved from Phema Edit keeps beside its Phema (its sources, field maps, refresh and values).
async function openSelectedPhema({phema,sourceMode,target,snapshotId=null,selectionKey=null,arrange,frame=null,values=null,settings=null}){
 // In the viewer's language for the toasts, and with their keys, so the chooser's status line redraws them in another language.
 if(!phema||!['parameters','snapshot'].includes(sourceMode))throw Object.assign(new Error(t('Resolved owner Phema required.')),{uiKey:'Resolved owner Phema required.',uiArgs:[]});
 // Snapshot mode opens this account's own saved Browser snapshot, chosen in New Data Browser.
 if(sourceMode==='snapshot'&&!/^[a-f0-9]{64}$/.test(snapshotId||''))throw Object.assign(new Error(t('Choose a saved snapshot.')),{uiKey:'Choose a saved snapshot.',uiArgs:[]});
 ({phema,sourceMode}=await openedEntry({phema,sourceMode}));
 // A Retis Window shows one Browser: what it opens takes its place.
 const previous=target==='current'||(RETIS&&ui.browsers.length)?active()||ui.browsers[0]||null:null;
 // In the viewer's language for the toasts, and with its key, so the chooser's status line redraws it in another language.
 if(!previous&&ui.browsers.length>=12)throw Object.assign(new Error(t('Close a browser before opening another.')),{uiKey:'Close a browser before opening another.',uiArgs:[]});
 const entry=phemaToEntry(phema),browser=createBrowser('CONTENT',entry);
 // Opening it is the request for its data; panels that wait for ↻ load once (never saved).
 browser.sourceMode=sourceMode;browser.contentSnapshotId=sourceMode==='snapshot'?snapshotId:null;browser.loadOnOpen=sourceMode==='parameters';
 // Opened with its defaults (no kept settings, no page values): its first good picture becomes the picture New Data Browser
 // shows for this layout, which is what opening it gives (#952: the chooser showed another window's drawings). Never saved.
 browser.layoutPreviewDue=sourceMode==='parameters'&&!settings&&!values;
 // The list entry it came from, so Change layout starts on it and not on a copy with the same id.
 browser.selectionKey=typeof selectionKey==='string'?selectionKey:null;
 if(settings)Object.assign(browser,{range:settings.range||browser.range,layoutTabs:settings.layoutTabs||{},fieldBindings:normalizeFieldBindings(settings.fieldBindings),refreshOverrides:normalizeRefreshOverrides(settings.refreshOverrides),contentOverrides:normalizeContentOverrides(settings.contentOverrides),instrumentOverrides:normalizeInstrumentOverrides(settings.instrumentOverrides),parameterValues:normalizeResearchState(settings.parameterValues)});
 // The sources last chosen for this Phema in this window come back (D8); they are newer than a saved copy's settings.
 const keptSources=phemaSources.get(phemaWindowKey(browser));if(keptSources)browser.contentOverrides=withKeptSources(browser.contentOverrides,keptSources);
 seenSources.set(browser,JSON.stringify(sourceParts(browser.contentOverrides)));
 // Page values it starts with, set before it is first drawn: a second drawing with other values cuts off its views' first calls.
 if(values)browser.parameterValues={...(browser.parameterValues||{}),...carriedValues(values,browser.design?.params)};
 let kept=null;
 if(RETIS)browser.previewId=retisKey;
 if(previous){browser.id=previous.id;browser.frame=previous.frame;browser.z=previous.z;browser.uiLanguage=previous.uiLanguage;if(ownWindow(previous))browser.placement=previous.placement;browser.previewId=RETIS?retisKey:previous.previewId;ui.browsers[ui.browsers.indexOf(previous)]=browser;}
 // A new window of a Phema the viewer placed before opens where they left it, maximized if it was, and clear of its
 // copies already open. Otherwise only the person's own Arrange windows (New Data Browser) tiles every window again.
 // Any other opening (an AI app's open_phema, a view's openPhema, Arrange windows off) leaves the open windows where
 // they are: the new one takes the place its caller laid out for it (the starter workspace), else a free tile, else
 // the next cascade step. Never rearrange automatically unless the person asks (Alvin, 2026-11-27).
 else{
  kept=placeRemembered(browser);
  if(kept)ui.arrange=false;
  else if(arrange===true)ui.arrange=true;
  else if(frame){browser.frame={...frame};ui.arrange=false;}
  // On the canvas it takes its Phema's last size from its own window when it has none here, clear of the windows open.
  else if(canvasDrawn()){
   const frames=ui.browsers.map(x=>x.frame),opening=openingFrame(frames,canvasBounds()),size=lastSize(browser);
   browser.frame=size?restoredFrame({...opening,...size},frames,canvasBounds()):opening;
  }
  ui.browsers.push(browser);
  // Separate windows: it opens in a Retis Window of its own once drawn (openPendingWindows).
  if(SEPARATE())browser.openWindow=true;
 }
 // A workspace showing one window maximized keeps doing so, with the new one in front: turning that view off would show
 // every other window again at its own size, which looks like the open windows were resized (Claude Test, 2026-12-11).
 ui.activeId=browser.id;ui.focus=RETIS||ui.focus||kept?.maximized===true;render();if(!await persist())toast(ui.storageError);
}
// A viewer panel asks for a Phema to copy (its Phema choice): New Data Browser opens to choose one, and the chosen
// Phema, with this Terminal's last screenshot of it, goes back to the panel, which keeps it as its page setting.
document.addEventListener('phemacast:viewer-choose-phema',event=>{
 const detail=event.detail||{};if(typeof detail.respond!=='function')return;
 detail.handled=true;
 try{phemaSelector.open({pick:choice=>detail.respond(choice)});}catch(error){toast(error.message);}
});
// 「更新為目前的版本」: a window whose page is an earlier version of one a program on this computer
// ships takes the program's current page in place, keeping its frame and the page values the current page still has.
document.addEventListener('click',event=>{
 const button=event.target.closest?.('[data-component-update]');if(!button)return;
 button.dispatchEvent(new CustomEvent('phemacast:update-component-page',{bubbles:true,detail:{key:button.dataset.componentUpdate}}));
});
document.addEventListener('phemacast:update-component-page',event=>{
 const id=event.target?.closest?.('[data-browser]')?.dataset?.browser,b=ui.browsers.find(x=>x.id===id);
 if(b)updateComponentPage(b,event.detail?.key).catch(error=>toast(error.message));
});
async function updateComponentPage(b,key){
 const phema=await currentComponentPage(api,key);
 if(!phema){toast(t('Open the current version from New Data Browser.'));return;}
 ui.activeId=b.id;
 await openSelectedPhema({phema,sourceMode:'parameters',target:'current',selectionKey:key,values:b.parameterValues||{}});
 // The window's views open again on the current page, as after its approval (connected.js), instead of each saying
 // the Phema changed until its ↻ is pressed (release 0.3.1, N5). A view with unsaved work is left as it is.
 const node=document.querySelector(`[data-browser="${CSS.escape(b.id)}"]`);if(node)reloadAgentViews(mountedAgentViews(node));
 if(ui.browsers.some(x=>x.id===b.id))toast(t('Updated to the current version.'));
}
// 開啟 Retis MAS 管理員 in the settings: the Manager this computer announces opens its own page in a
// new window, as New Data Browser opens it; the settings close first.
document.addEventListener('phemacast:open-manager',()=>{openManager().catch(error=>toast(error.message));});
async function openManager(){
 const found=await managerPage(api);
 if(!found){toast(t('Open {0} from New Data Browser.','Retis MAS Manager'));return;}
 if(ui.modal)closeModal();
 await openSelectedPhema({phema:found.phema,sourceMode:'parameters',target:'new',selectionKey:found.key});
}
// The openPhema action (Terminal controls C4): a Phema kept in this Terminal's library opens at once with the page
// values passed to it, in a new panel, in place of the panel that asked, or in a new workspace; any other Phema is
// chosen in New Data Browser. `as` keeps the opened panel's handle for later setPanelParameters ($opened).
document.addEventListener('phemacast:control-action',event=>{
 const detail=event.detail||{};if(detail.kind!=='openPhema')return;
 const id=event.target?.closest?.('[data-browser]')?.dataset?.browser,origin=ui.browsers.find(b=>b.id===id);
 if(origin)openPhemaFrom(origin,detail).catch(error=>toast(error.message));
});
async function openPhemaFrom(origin,{phema,parameters={},where='newPanel',link='none',as}){
 const listed=(await api('/api/kept-phemas'))?.phemas||[];
 const row=listed.find(r=>r.id===phema||r.source?.key===phema||r.name===phema);
 if(!row){toast(t('Open {0} from New Data Browser.',String(phema??'')));try{phemaSelector.open({target:'new'});}catch{}return;}
 const kept=await api('/api/kept-phemas/'+encodeURIComponent(row.id));
 const values=Object.fromEntries(Object.entries(parameters&&typeof parameters==='object'?parameters:{}).filter(([key,value])=>/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(key)&&value!==undefined&&JSON.stringify(value).length<=32768));
 if(where==='newWorkspace'){
  if(ui.workspaces.length>=32)throw new Error(t('This Terminal supports up to 32 workspaces.'));
  captureWorkspace();let name=String(row.name||phema).slice(0,56);
  for(let n=2;ui.workspaces.some(w=>w.name===name);n++)name=String(row.name||phema).slice(0,52)+' '+n;
  const w={id:crypto.randomUUID(),name,updatedAt:Date.now(),browsers:[],activeId:null,focus:false,arrange:true,terminalDraft:''};
  ui.workspaces.push(w);selectWorkspace(w);
 }
 if(where==='replaceThis')ui.activeId=origin.id;
 await openSelectedPhema({phema:kept.phema,settings:kept.settings||null,sourceMode:'parameters',target:where==='replaceThis'?'current':'new',selectionKey:row.source?.key||null});
 const opened=ui.browsers.find(b=>b.id===ui.activeId);if(!opened)return;
 opened.parameterValues={...(opened.parameterValues||{}),...values};
 if(link==='sameGroup'&&origin.linkGroup)opened.linkGroup=origin.linkGroup;
 if(typeof as==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(as)){const keeper=where==='replaceThis'?opened:origin;keeper.opened={...(keeper.opened||{}),[as]:thisWindow()+'|'+opened.id};}
 render();await persist();
}
// The side rail (Favourites, Recent, My Files) and saved page groups (side-rail.js): what it may use of this page.
function installSideRail(){
 sideRail.install({api,toast,render,persist,user:()=>runtime.user,workspaces:()=>ui.workspaces,current:currentWorkspace,
  activeId:()=>ui.activeId,maximized:()=>!SEPARATE()&&ui.focus===true,separate:SEPARATE,loadWorkspace,chooser:()=>phemaSelector.open({target:'new'}),
  snapshot:list=>workspaceSnapshot({id:'',name:'',browsers:list,activeId:null}).browsers,
  hydrate:pages=>workspaceFromSaved({id:'group',name:'',updatedAt:Date.now(),browsers:pages,activeIndex:0,focus:false}).browsers,
  openPhema:(phema,selectionKey,settings=null)=>openSelectedPhema({phema,settings,sourceMode:'parameters',target:'new',selectionKey}),
  // A library page Recent remembers by its catalog key opens from that library again, as search opens it.
  openKey:async key=>{const at=key.indexOf(':');
   if(at<1||!await phemaSelector.openByKey({key:key.slice(at+1),prefixes:[key.slice(0,at+1)],parameters:{},options:{arrange:false}}))
    throw new Error(t('That page is no longer in its library; search again.'));},
  // A saved group's pages join this workspace, or a new one named after the group, as they were left: `maximized` is
  // the place in the group of the page that filled the workspace, or null.
  async addPages(browsers,{workspaceName,maximized=null}={}){
   if(workspaceName){
    if(ui.workspaces.length>=32)throw new Error(t('This Terminal supports up to 32 workspaces.'));
    captureWorkspace();let name=workspaceName.slice(0,56);
    for(let n=2;ui.workspaces.some(w=>w.name===name);n++)name=workspaceName.slice(0,52)+' '+n;
    const w={id:crypto.randomUUID(),name,updatedAt:Date.now(),browsers:[],activeId:null,focus:false,arrange:false,terminalDraft:''};
    ui.workspaces.push(w);selectWorkspace(w);
   }
   for(const b of browsers){b.z=++topZ;if(SEPARATE())b.openWindow=true;ui.browsers.push(b);}
   const filling=SEPARATE()?null:browsers[maximized]||null;if(filling)filling.z=++topZ;
   ui.activeId=(filling||browsers.at(-1))?.id||ui.activeId;ui.focus=!!filling;
   render();await persist();
  }});
}
