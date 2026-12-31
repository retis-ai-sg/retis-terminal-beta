/** What a person made in an agent's view, which their Terminal keeps for it (phemacastAgentView.kept): conversations,
 * lists, typed inputs, agreements. An update of the view must not lose it, and nothing replaces what was not read.
 *
 * The Terminal answers {key, value, keptAt}, `value` null when it keeps nothing. What was kept under another release of the
 * view is no longer its value. A Terminal that can still hand that over says so in every answer: `earlier` is
 * {value, keptAt}, or null. One without `earlier` erases such an entry when it is asked for it. So a view that starts using
 * this keeps its work under a new name, and `first`, the name its releases before kept it under, is only read where
 * `earlier` is there. Elsewhere it waits, untouched.
 *
 * Results that can be read again, pane sizes, sorts and open tabs need none of this: keep those as before.
 *
 * Import-free, so a view without a bundler can put it before its own script (phemacast/agent_view/saved_work.py). */
export const SAVED_MS=10000;
const failure=(code,text)=>Object.assign(Error(text),{code});
/** `promise`, or a failure with code 'late' after `ms` (the confined frame's timers wait 30 s at most). */
function within(promise,ms){
 return new Promise((resolve,reject)=>{
  const timer=setTimeout(function savedLate(){reject(failure('late','The Terminal did not answer in time.'));},Math.min(ms,30000));
  Promise.resolve(promise).then(value=>{clearTimeout(timer);resolve(value);},error=>{clearTimeout(timer);reject(error);});
 });
}
/** What is kept under `key`: {value, hands}, `hands` saying that this container hands over what an earlier release kept.
 * Fails with code 'late' when no answer comes, and 'unknown' when it isn't what the view keeps (`check`). */
export async function readSaved(kept,key,{check=()=>true,ms=SAVED_MS}={}){
 const answer=await within(Promise.resolve().then(()=>kept.read(key)),ms);
 if(answer===null||answer===undefined)return {value:null,hands:false};
 if(typeof answer!=='object'||!('value' in answer))throw failure('unknown','The Terminal answered something this view does not know.');
 const value=answer.value??answer.earlier?.value??null;
 if(value!==null&&!check(value))throw failure('unknown','What is saved is not what this view keeps.');
 return {value,hands:'earlier' in answer};
}
/** Rows an earlier release kept, before those made since. Those already brought in are not brought in again. */
export function rowsBeside(before,since){
 const has=new Set((since||[]).map(row=>JSON.stringify(row)));
 return (before||[]).every(row=>has.has(JSON.stringify(row)))?[...(since||[])]:[...before,...(since||[])];
}
/** Rows that go by a key (a consent's provider, a list's id): those made since, then an earlier release's others. */
export function othersBeside(before,since,key){
 return [...(since||[]),...(before||[]).filter(row=>!(since||[]).some(one=>one?.[key]===row?.[key]))];
}
/** One thing a view keeps for a person.
 *
 * - name, first: the name it is kept under, and the one the releases before this one used.
 * - check(value): whether a value is what the view keeps. Any other is left as it is.
 * - join(value, before): both as one, when each of the two names has something. By default the newer.
 * - adopt(value): what was read goes on the page, once, beside whatever the person made there meanwhile.
 *
 * open() reads it and answers whether it was read. keep(current) writes `current()`, reading first when that has not
 * happened yet: it answers false, having written nothing, when it can't. forget() drops what is kept. */
export function savedWork(kept,{name,first=null,check,join=value=>value,adopt=()=>{},ms=SAVED_MS}){
 let loaded=false,cleared=false,loading=null,last=Promise.resolve();
 // While an AI app's action runs a view may not drop what is kept; an empty value says the same.
 const drop=key=>typeof kept.drop==='function'?Promise.resolve().then(()=>kept.drop(key)).catch(()=>kept.write(key,null)):kept.write(key,null);
 // What an earlier release kept goes with it, where this Terminal hands it over: it would come back at the next opening.
 const clear=async()=>{await within(drop(name),ms);if(first!==null&&saved.hands)await within(drop(first),ms);};
 async function load(){
  const own=await readSaved(kept,name,{check,ms});saved.hands=own.hands;
  const before=first!==null&&own.hands?(await readSaved(kept,first,{check,ms})).value:null;
  const value=before===null?own.value:own.value===null?before:join(own.value,before);
  loaded=true;
  if(cleared){await clear();return true;}  // the person cleared it before it was read
  if(value!==null)adopt(value);
  // Saved under this view's own name before the first one goes; if that fails it is brought in at the next opening.
  if(before!==null)try{await within(kept.write(name,value),ms);await within(drop(first),ms);}catch{}
  return true;
 }
 const saved={
  /** `error`: why the last reading failed. `hands`: this Terminal hands over what an earlier release kept. */
  loaded:()=>loaded,error:null,hands:false,
  async open(){
   if(loaded||!kept)return !!kept;
   if(!loading)loading=load().then(done=>{saved.error=null;return done;},error=>{saved.error=error;return false;}).finally(()=>{loading=null;});
   return loading;
  },
  keep(current){
   if(!kept)return Promise.resolve(false);
   // One after another, so an earlier write never lands on a later one.
   return last=last.then(async()=>{
    if(!await saved.open())return false;
    try{await within(kept.write(name,current()),ms);return true;}catch{return false;}
   });
  },
  async forget(){if(!kept)return false;if(!loaded){cleared=true;return saved.open();}try{await loading;await last;await clear();return true;}catch{return false;}},
 };
 return saved;
}
