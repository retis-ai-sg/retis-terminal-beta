/* Calls a view sends to the same program at another of its places (`invokeAt(key, request)`; T-CC2, approved by Alvin
 * on 2026-12-14: "a page may send a call to the same program at another of its places, carrying the person's device and
 * account, and that program decides"). Generic mounting only; no application adapters.
 *
 * A call goes exactly as that place's own page would send it (`openPlace(key)` opens that page): through the view's
 * composition channel over a Phema instance of the same page there, whose references the container already routes to
 * that place (this computer, a paired computer or through Plaza and Pipeline). Nothing here names an operation, grants
 * anything or knows the program: the channel takes only the references the view's own release declares, and the program
 * at that place decides every call from who asks.
 *
 * `open(key)` is the container's. It reads the view's places again (never the page's word for the key) and refuses a
 * key that is not one of them. For the view's own place it answers {current: true}: the call goes through the view's
 * own channel, as a plain `invoke` does. For another it opens the page it keeps for that place as an instance with no
 * window, {remoteId, agentId, close()}: `agentId` is the program there, the one its references must name.
 * `channel(reference, instance)` makes a composition channel over that instance (renderer.mjs). Each place's channel is
 * kept while the view is open and released with it.
 */
export const PLACE_CALL_WORDS={closed:'The view closed before the call was sent.',unavailable:"This page isn't available at that place."};

/** Null without the container's two adapters: such a container sends no call to another place. */
export function createPlaceCalls({open,channel}={}){
 if(typeof open!=='function'||typeof channel!=='function')return null;
 const places=new Map();let closed=false;
 const release=place=>{try{place?.link?.close?.();}catch{}Promise.resolve().then(()=>place?.instance?.close?.()).catch(()=>{});};
 async function opened(key,reference){
  const found=await open(key);
  if(found?.current===true)return {current:true};
  if(!found||typeof found.remoteId!=='string'||!found.remoteId||typeof found.agentId!=='string'||!found.agentId){
   Promise.resolve().then(()=>found?.close?.()).catch(()=>{});throw Error(PLACE_CALL_WORDS.unavailable);}
  const place={instance:found,link:null};
  try{
   // The same declared references and sourced the same way; only the program they name is that place's.
   place.link=channel({...structuredClone(reference),agentId:found.agentId},{remoteId:found.remoteId});
   await place.link.initialize();
  }catch(error){release(place);throw error;}
  if(closed){release(place);throw Error(PLACE_CALL_WORDS.closed);}
  return place;
 }
 const drop=(key,entry)=>{if(places.get(key)===entry){places.delete(key);entry.then(release,()=>{});}};
 return {
  /** The answer of `request` sent to the program at `key`: through `own` (the view's channel) at the view's own place. */
  async invoke(key,request,{own,reference}){
   for(let attempt=0;;attempt++){
    if(closed)throw Error(PLACE_CALL_WORDS.closed);
    let entry=places.get(key);
    if(!entry){
     entry=opened(key,reference);places.set(key,entry);
     // A place that could not be opened is asked for again at the next call.
     entry.catch(()=>{if(places.get(key)===entry)places.delete(key);});
    }
    const place=await entry;
    if(place.current)return own.invoke(request);
    try{return await place.link.invoke(request);}
    catch(error){
     // The Terminal let that instance go (it was idle, or the Terminal restarted): the next call opens it again, and
     // this one is sent again only when it never left.
     if(error?.status===404){drop(key,entry);if(!error.dispatchOccurred&&attempt===0)continue;}
     throw error;
    }
   }
  },
  /** Release every place this view opened; later calls are refused. */
  close(){closed=true;for(const entry of places.values())entry.then(release,()=>{});places.clear();},
  get size(){return places.size;}
 };
}
