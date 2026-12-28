/** Saved page groups and the side rail's rows: the parts with no page or network in them (my_files.py keeps them).
 *
 * - A saved group is a set of open pages (Phema windows) the person put together and named. It keeps each page as a
 *   workspace keeps it, with its place, its page values and its link group, and reopens with its pages still linked.
 * - The side rail lists Favourites (starred items), Recent (items opened lately) and My Files (saved pages, saved
 *   groups and this window's workspaces). An item is named by its kind and key; its name and details come from where
 *   it lives now. Nothing here knows what a page shows. */
export const LINK_COLOURS=['red','amber','green','teal','blue','purple'];
export const COLOUR_NAMES={red:'Red',amber:'Amber',green:'Green',teal:'Teal',blue:'Blue',purple:'Purple'};
export const MAX_PAGES=12;
export const KIND_NAMES={page:'Page',group:'Group',workspace:'Workspace'};
// What a page in a group never keeps: handles to this session's panels and drafts the person was typing.
const DROPPED=['previewId','terminalDocumentId','opened','messages','discussionDrafts','interactionDrafts','commandDraft','z'];

/** Pages as a group keeps them, from the workspace's own saved form of each. */
export function groupPages(snapshots){
 return (snapshots||[]).slice(0,MAX_PAGES).map(page=>Object.fromEntries(Object.entries(page||{}).filter(([key])=>!DROPPED.includes(key))));
}
/** Which of a group's pages fills the workspace, by its place in the group, when the workspace shows one page maximized:
 * the active page, else the chosen page nearest the front; null when the workspace shows its pages as windows. */
export function maximizedPage(chosen,{maximized=false,activeId=null}={}){
 const list=(chosen||[]).slice(0,MAX_PAGES);
 if(!maximized||!list.length)return null;
 const active=list.findIndex(b=>b.id===activeId);
 return active>=0?active:list.reduce((best,b,index)=>(b.z||0)>(list[best].z||0)?index:best,0);
}
/** The link group every page shares, or null. */
export function commonLink(pages){
 const groups=new Set((pages||[]).map(page=>LINK_COLOURS.includes(page?.linkGroup)?page.linkGroup:null));
 return groups.size===1?[...groups][0]:null;
}
/** The pages the Save group dialog starts with: the pages linked with the one in front, else every open page. */
export function startingChoice(browsers,activeId){
 const list=browsers||[],active=list.find(b=>b.id===activeId);
 const linked=active&&LINK_COLOURS.includes(active.linkGroup)?list.filter(b=>b.linkGroup===active.linkGroup):[];
 return (linked.length>1?linked:list).slice(0,MAX_PAGES).map(b=>b.id);
}
/** The colour a saved group's pages take: the one they share, else the one in front's, else the first no open page uses. */
export function suggestedColour(chosen,browsers,activeId){
 const shared=commonLink(chosen);if(shared)return shared;
 const active=(chosen||[]).find(b=>b.id===activeId);if(LINK_COLOURS.includes(active?.linkGroup))return active.linkGroup;
 const used=new Set((browsers||[]).map(b=>b.linkGroup));
 return LINK_COLOURS.find(colour=>!used.has(colour))||LINK_COLOURS[0];
}
/** A reopened group's link colours: pages linked together when saved stay linked together, each set taking its own
 * colour if no page already open uses it, else a colour nobody uses (else its own, when all six are taken). */
export function relink(pages,usedColours){
 const used=new Set([...(usedColours||[])].filter(Boolean)),map=new Map();
 for(const page of pages||[]){
  const colour=LINK_COLOURS.includes(page?.linkGroup)?page.linkGroup:null;
  if(!colour||map.has(colour))continue;
  const free=!used.has(colour)?colour:LINK_COLOURS.find(c=>!used.has(c))||colour;
  map.set(colour,free);used.add(free);
 }
 return (pages||[]).map(page=>({...page,linkGroup:map.get(page?.linkGroup)||null}));
}
/** A name not yet used among `names`: the name itself, else with 2, 3… after it. */
export function freeName(name,names,limit=60){
 const taken=new Set([...(names||[])].map(n=>String(n).toLocaleLowerCase()));
 const base=String(name||'').trim().slice(0,limit);if(!taken.has(base.toLocaleLowerCase()))return base;
 for(let n=2;;n++){const next=base.slice(0,limit-String(n).length-1)+' '+n;if(!taken.has(next.toLocaleLowerCase()))return next;}
}

// ---- The rail's rows ---------------------------------------------------------------------------------------------
const itemKey=(kind,key)=>kind+':'+key;
export const rowKey=row=>itemKey(row.kind,row.key);
/** The kept Phema an open page came from, if this Terminal keeps it. */
export function keptFor(browser,kept){
 const key=browser?.selectionKey,id=browser?.customLayout?.id,name=browser?.customLayout?.name;
 return (kept||[]).find(row=>key&&row.source?.key===key)||(kept||[]).find(row=>id&&(row.id===id||row.source?.key===id))
  ||(kept||[]).find(row=>name&&row.name===name&&!key)||null;
}
/** The item a newly opened page is, for Recent: the kept Phema when there is one; else the library page it came from
 * by its catalog key (`catalog:<key>`), so Recent opens it again from that library; else the Phema by its own id.
 * `shown(title)` names a page as the window shows it (its Phema's own catalog in the window's language), so Favourites
 * and Recent read 個股頁 where the Phema's own name is Stock page. A page this Terminal keeps keeps
 * the name it was kept under, in its Phema's own words for that name where it has them (#814). */
export function openedItem(browser,kept,shown=title=>title){
 const row=keptFor(browser,kept);
 if(row){const title=row.name||browser.customLayout?.name||'Page';return {kind:'page',key:row.id,name:String(shown(title)||title).slice(0,60)};}
 const title=browser?.customLayout?.name||browser?.design?.title||'Page',name=String(shown(title)||title).slice(0,60);
 const selection=String(browser?.selectionKey||'');
 if(/^[a-z][a-z-]{0,30}:[A-Za-z0-9_.:-]{1,150}$/.test(selection))return {kind:'page',key:'catalog:'+selection,name};
 const id=String(browser?.customLayout?.id||'').replace(/[^A-Za-z0-9_.:-]/g,'-').slice(0,190);
 if(!id)return null;
 return {kind:'page',key:'phema:'+id,name};
}
/** Every item the rail can show now, by its kind and key: saved pages, saved groups, this window's workspaces.
 * `named(row)` names a kept page as the window shows it (its own catalog in the window's language). */
export function fileRows({kept=[],groups=[],workspaces=[],currentWorkspace=null,stars=[],named=row=>row.name||'Page'}={}){
 const starred=new Set((stars||[]).map(rowKey));
 const rows=[
  ...kept.map(row=>({kind:'page',key:row.id,name:named(row)||row.name||'Page',when:row.savedAt?row.savedAt*(row.savedAt<1e12?1000:1):null,description:row.description||'',source:row.source||null})),
  ...groups.map(group=>({kind:'group',key:group.id,name:group.name,when:group.updatedAt||group.savedAt||null,pages:group.pages,titles:group.titles||[],titleNames:group.titleNames||[],linkGroup:group.linkGroup||null,savedAt:group.savedAt||null})),
  ...workspaces.map(w=>({kind:'workspace',key:w.id,name:w.name,when:w.updatedAt||null,pages:(w.browsers||[]).length,current:w.id===currentWorkspace})),
 ];
 return rows.map(row=>({...row,starred:starred.has(rowKey(row))}));
}
/** Favourites or Recent: each kept item with what is known of it now; one no longer there says so. */
export function listedRows(items,files,stars=[]){
 const known=new Map((files||[]).map(row=>[rowKey(row),row])),starred=new Set((stars||[]).map(rowKey));
 return (items||[]).map(item=>{
  const now=known.get(rowKey(item));
  // A page this Terminal doesn't keep is a reference: one from an agent's library by its catalog key opens from that
  // library again (`opens`); one named only by its Phema opens from New Data Browser. Anything else that is gone says so.
  const library=item.kind==='page'&&item.key.startsWith('catalog:');
  const reference=item.kind==='page'&&(library||item.key.startsWith('phema:'));
  return now?{...now,at:item.at}:{kind:item.kind,key:item.key,name:item.name,at:item.at,missing:!reference,reference,opens:library,starred:starred.has(rowKey(item))};
 });
}
