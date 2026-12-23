/** The single protected, effect-free, empty-input read an owner declares as its workspace entry, or null. */
export function workspaceEntryReference(entry){
 const content=entry?.phema?.sections?.flatMap(s=>s.content||[]).filter(s=>s.type==='phemacast:composition');
 const refs=content?.length===1?content[0].references:[];
 const ref=refs?.length===1?refs[0]:null;
 const effects=ref?.extensions?.['phemacast:operation-effects'];
 const schema=ref?.interaction?.inputSchema;
 const empty=schema?.type==='object'&&schema.additionalProperties===false&&Object.keys(schema.properties||{}).length===0&&!(schema.required||[]).length;
 if(entry?.source_mode!=='parameters'||!ref||ref.kind!=='pulse'||!ref.extensions?.['phemacast:operation-binding']||
    !effects||Object.keys(effects).length!==5||Object.values(effects).some(v=>v!==false)||!empty||Object.keys(ref.inputs||{}).length)
  return null;
 return ref;
}

// Why an entry did not open, each thrown with its key, as phema-selector.js throws them, and in the viewer's language
// when the caller gives its text() (a toast shows only the message): the entry is not one the Terminal may run, a step
// of its read could not be checked, or the owner answered with no Phema it resolved. Each is a catalog sentence.
const NOT_AN_ENTRY='The declared entry must be a protected, effect-free read with no inputs.';
const NO_MOUNT='Entry mount returned no identity.';
const NO_TRANSPORT='Protected entry transport is unavailable.';
const NOT_PREPARED='Entry preparation could not be verified.';
const NOT_VERIFIED='Entry result could not be verified.';
const UNRESOLVED='The owner did not return a resolved Phema.';
const failed=(key,text)=>Object.assign(new Error(text(key)),{uiKey:key,uiArgs:[]});

/** Resolve one declared, effect-free, empty-input owner entry through host grants. */
export async function resolveWorkspaceEntry({entry,request,toEntry,workspaceId,signal,text=key=>key}){
 const ref=workspaceEntryReference(entry);
 if(!ref)throw failed(NOT_AN_ENTRY,text);
 // No caller passes a signal today, so no one is shown this; a caller that cancels knows why.
 const check=()=>{if(signal?.aborted)throw new DOMException('Entry opening cancelled.','AbortError');};
 let mount;
 try{
  check();
  // Do not abort creation mid-response: retain its identity so cleanup always runs.
  mount=await request('/api/instances',{method:'POST',body:{entry:toEntry(entry.phema),command:'CONTENT',sourceMode:'parameters',workspaceId}});
  if(!mount?.id)throw failed(NO_MOUNT,text);
  check();
  const capability=mount.content?.transportCapability;
  if(capability?.id!=='phemacast:neutral-operation-form'||!['1.0.0','1.1.0'].includes(capability.version))throw failed(NO_TRANSPORT,text);
  const path='/api/instances/'+encodeURIComponent(mount.id)+'/content';
  const intent=crypto.randomUUID().replaceAll('-','');
  const prepared=await request(path,{method:'POST',body:{operation:'prepare-interaction',references:[ref.id],inputs:{},requestKey:intent}});
  check();
  if(prepared.intentId!==intent||prepared.state!=='prepared'||!/^[a-f0-9]{64}$/.test(prepared.wireDigest))throw failed(NOT_PREPARED,text);
  const result=await request(path,{method:'POST',body:{operation:'invoke-interaction',references:[ref.id],requestKey:intent,wireDigest:prepared.wireDigest}});
  check();
  if(result.intentId!==intent||result.wireDigest!==prepared.wireDigest||result.state!=='complete')throw failed(NOT_VERIFIED,text);
  const value=result.value;
  if(!value?.phema||value.resolved===false||!['parameters','snapshot'].includes(value.source_mode))throw failed(UNRESOLVED,text);
  toEntry(value.phema); // Validate composition before the visible workspace changes.
  return {phema:value.phema,sourceMode:value.source_mode};
 }finally{
  if(mount?.id)await request('/api/instances/'+encodeURIComponent(mount.id),{method:'DELETE'});
 }
}
