/**
 * The sources chosen for each Phema in this Terminal window, so they come back when it opens again (#895, D8
 * "Remember them", decided 2026-12-25).
 *
 * A Browser keeps its choices in its content overrides: under ':phema' the Phema's default source for each schema and
 * whether blocks show their sources, and on each block its own source for a schema (`sources`) or for the block
 * (`sourceAgentId`). Those parts alone are kept here, as a preference of the window (`phemaSources`, per account and
 * Terminal window, in the Terminal's store with its other settings, never in browser storage), keyed by the Phema's own
 * id as its window places are (phema-windows.js). A saved workspace keeps its own overrides; these apply only when a
 * Phema opens in a new window.
 */

/** The most Phemas kept, newest first. */
export const PHEMA_SOURCES_LIMIT=100;
const KEY_LENGTH=200,PATHS=256,SCHEMAS=32;
const PATH=/^[A-Za-z0-9_.:-]+(?:\/[A-Za-z0-9_.:-]+)*$/,NAME=/^[A-Za-z0-9_.:-]+$/;
const name=(value,most)=>typeof value==='string'&&value.length<=most&&NAME.test(value);

function schemaSources(value){
 if(!value||typeof value!=='object'||Array.isArray(value))return null;
 const kept={};
 for(const [schema,agent] of Object.entries(value).slice(0,SCHEMAS))if(name(schema,120)&&name(agent,200))kept[schema]=agent;
 return Object.keys(kept).length?kept:null;
}

/** Only the source parts of a Browser's content overrides: each path's `sources`, a block's `sourceAgentId`, and
 * ':phema''s `showSource`. Refresh, timeouts and every other part stay with the Browser. */
export function sourceParts(overrides){
 const parts={};
 if(!overrides||typeof overrides!=='object'||Array.isArray(overrides))return parts;
 for(const [path,policy] of Object.entries(overrides).slice(0,PATHS)){
  if(!PATH.test(path)||path.length>1200||!policy||typeof policy!=='object')continue;
  const kept={},sources=schemaSources(policy.sources);
  if(sources)kept.sources=sources;
  if(path===':phema'){if(policy.showSource===true)kept.showSource=true;}
  else if(name(policy.sourceAgentId,200))kept.sourceAgentId=policy.sourceAgentId;
  if(Object.keys(kept).length)parts[path]=kept;
 }
 return parts;
}

function row(value){
 if(!value||typeof value!=='object'||typeof value.phema!=='string'||!value.phema||value.phema.length>KEY_LENGTH)return null;
 if(!Number.isInteger(value.at)||value.at<=0)return null;
 const sources=sourceParts(value.sources);
 return Object.keys(sources).length?{phema:value.phema,sources,at:value.at}:null;
}

/** The kept choices as the store holds them: valid rows only, one per Phema, newest first, at most the limit. */
export function normalizePhemaSources(value){
 const seen=new Set();
 return (Array.isArray(value)?value:[]).map(row).filter(Boolean).sort((a,b)=>b.at-a.at)
  .filter(item=>!seen.has(item.phema)&&seen.add(item.phema)).slice(0,PHEMA_SOURCES_LIMIT);
}

/** A Browser's overrides with the kept choices put back: a kept part replaces the same part, path by path, so a saved
 * copy's refresh or timeout for a block stays. A remembered choice is newer than a saved copy's settings, so it wins. */
export function withKeptSources(overrides,kept){
 const result={...(overrides||{})};
 for(const [path,parts] of Object.entries(kept||{}))result[path]={...(result[path]||{}),...parts};
 return result;
}

/**
 * The window's kept choices. `read()` gives the list the store last sent; `write(list)` saves the whole list. Saves go
 * one at a time, and changes made while one is on its way go together in the next, so the store ends with the last.
 */
export function createPhemaSources({read,write,now=()=>Date.now()}){
 let pending=null,saving=null;
 const list=()=>pending||normalizePhemaSources(read());
 async function flush(){
  while(pending){
   const value=pending;
   try{await write(value);}
   catch(error){console.warn('Phema sources were not saved:',error?.message||error);}
   if(pending===value)pending=null;
  }
  saving=null;
 }
 function save(value){pending=value;if(!saving)saving=flush();}
 return {
  /** The kept source parts of a Phema, or null. */
  get(key){return key?list().find(item=>item.phema===key)?.sources||null:null;},
  /** Keep a Phema's source parts; nothing chosen drops its row. Writes only when the row changes. */
  remember(key,parts){
   if(!key||typeof key!=='string'||key.length>KEY_LENGTH)return null;
   const sources=sourceParts(parts),rows=list(),previous=rows.find(item=>item.phema===key)||null;
   if(!Object.keys(sources).length){if(previous)save(rows.filter(item=>item!==previous));return null;}
   if(previous&&JSON.stringify(previous.sources)===JSON.stringify(sources))return previous;
   const value={phema:key,sources,at:Math.max(now(),(previous?.at||0)+1)};
   save(normalizePhemaSources([value,...rows.filter(item=>item.phema!==key)]));
   return value;
  },
  /** Resolves once every change so far is saved (or failed to save). */
  settled(){return saving||Promise.resolve();},
 };
}
