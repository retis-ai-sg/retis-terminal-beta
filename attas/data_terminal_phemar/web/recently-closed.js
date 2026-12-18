/**
 * Recently closed (最近關閉) in this Terminal window: the newest 10 Phemas closed here, each for 7 days, so one reopens
 * as it was, with whatever it kept in its window (Alvin, 2026-12-14, D2). The Terminal's store keeps
 * the list for the account and window (recently_closed.py), never browser storage, so a reload keeps it. Signed out,
 * it lives in this page only. Reopening one takes it out of the list.
 *
 * Generic container code: an entry is a Browser as the workspace saves it, and nothing here reads what it holds.
 */
export const KEEP=10;
export const KEEP_MS=7*86400000;

/**
 * `request(path, options)` is the page's own call to its Terminal; `signedIn()` says whether the window has an account;
 * `changed()` is called whenever the list changes. Items are {id, title, ticker, closedAt}, newest first.
 */
export function createRecentlyClosed({request,signedIn=()=>false,changed=()=>{},now=()=>Date.now()}={}){
  // An item's `id` is the one shown, and never changes while the page has it; `remote` is the Terminal's own id for it,
  // once the Terminal keeps it.
  let items=[],generation=0;
  const fresh=list=>list.filter(item=>now()-item.closedAt<KEEP_MS).slice(0,KEEP);
  const tell=()=>{try{changed();}catch{}};
  const path=id=>'/api/recently-closed/'+encodeURIComponent(id);
  return {
    get items(){items=fresh(items);return items.map(({id,title,ticker,closedAt})=>({id,title,ticker,closedAt}));},
    /** The account's list for this window, from the Terminal; signed out, it starts empty. A Phema closed while the
     * list was on its way, and not kept by the Terminal yet, stays first. */
    async load(){
      const mine=++generation;
      if(!signedIn()){items=[];tell();return;}
      const answer=await request('/api/recently-closed');
      if(mine!==generation)return;
      const kept=(Array.isArray(answer?.items)?answer.items:[]).filter(item=>item&&typeof item.id==='string')
        .map(item=>({id:item.id,remote:item.id,title:String(item.title||''),ticker:String(item.ticker||''),closedAt:Number(item.closedAt)*1000||now()}));
      const known=new Map(items.filter(item=>item.remote).map(item=>[item.remote,item]));
      const pending=items.filter(item=>!item.settled&&item.saving);
      items=fresh([...pending,...kept.map(item=>known.get(item.id)||item)].sort((a,b)=>b.closedAt-a.closedAt));
      tell();
    },
    /** A Phema just closed: first in the list, kept by the Terminal for the account and window. */
    add({snapshot,title='',ticker=''}){
      const item={id:'local-'+crypto.randomUUID(),remote:null,title:String(title),ticker:String(ticker),closedAt:now(),snapshot};
      items=fresh([item,...items]);tell();
      if(signedIn())item.saving=request('/api/recently-closed',{method:'POST',body:{snapshot,title,ticker}})
        .then(saved=>{if(typeof saved?.id==='string')item.remote=saved.id;},()=>{}).finally(()=>{item.settled=true;});
      return item;
    },
    /** The Browser entry `id` keeps (as the workspace saves it), or null; it stays listed until `remove`. */
    async take(id){
      const item=items.find(entry=>entry.id===id);if(!item)return null;
      await item.saving;
      let snapshot=item.snapshot||null;
      if(!snapshot&&item.remote&&signedIn())snapshot=(await request(path(item.remote)))?.snapshot||null;
      return snapshot?{item:{id:item.id,title:item.title,ticker:item.ticker,closedAt:item.closedAt},snapshot}:null;
    },
    /** Forgets entry `id`: once it is open again, or when it can no longer open. */
    async remove(id){
      const item=items.find(entry=>entry.id===id);if(!item)return;
      items=items.filter(entry=>entry!==item);tell();
      await item.saving;
      if(signedIn()&&item.remote)await request(path(item.remote),{method:'DELETE'}).catch(()=>{});
    },
  };
}
