/** Visible operation feedback bundled by the owner; no host or network access. */
const labels={en:'Loading…','zh-Hant':'載入中…','zh-TW':'載入中…','zh-Hans':'加载中…','zh-CN':'加载中…',ja:'読み込み中…',es:'Cargando…',fr:'Chargement…'};

// `elapsed`, when a caller gives it, says a whole number of seconds in the viewer's language (n=>'3 s'): the line then
// counts the seconds it has shown, from 0, as every waiting line does. The count is hidden from screen readers, so the
// polite live region doesn't read a number every second. Without it the line is as it was.
export function createOwnerBusy(root,{locale='en',label,elapsed}={}){
 let count=0,indicator=null,closed=false,previousBusy=root.getAttribute('aria-busy'),ticker=0;
 const controls=new Map();
 const text=()=>typeof label==='function'?label():labels[typeof locale==='function'?locale():locale]||labels.en;
 const remove=()=>{clearTimeout(ticker);indicator?.remove();indicator=null;};
 function restore(control,record){
  for(const [key,value] of Object.entries(record.attributes))value===null?control.removeAttribute(key):control.setAttribute(key,value);
  control.classList.remove('phemacast-operation-pending');
 }
 function paint(){
  if(closed)return;
  if(!count){remove();previousBusy===null?root.removeAttribute('aria-busy'):root.setAttribute('aria-busy',previousBusy);return;}
  // Body-level automatic work never adds a global banner. Local views and explicit controls keep feedback.
  if(root===document.body&&!controls.size){remove();root.setAttribute('aria-busy','true');return;}
  if(!indicator?.isConnected){
   indicator=document.createElement('div');indicator.className='phemacast-operation-loading';indicator.setAttribute('role','status');indicator.setAttribute('aria-live','polite');
   const spinner=document.createElement('span');spinner.className='phemacast-operation-spinner';spinner.setAttribute('aria-hidden','true');
   const message=document.createElement('span');message.textContent=text();indicator.append(spinner,message);root.prepend(indicator);
   clearTimeout(ticker);
   if(typeof elapsed==='function'){
    const seconds=document.createElement('small'),started=Date.now();seconds.className='phemacast-operation-elapsed';seconds.setAttribute('aria-hidden','true');
    // Each tick also redraws the label when the viewer's language changed meanwhile, so the line never mixes languages.
    const show=()=>{const now=text();if(message.textContent!==now)message.textContent=now;seconds.textContent=elapsed(Math.round((Date.now()-started)/1000));};
    const tick=()=>{show();ticker=setTimeout(tick,1000-((Date.now()-started)%1000));};
    show();indicator.append(seconds);ticker=setTimeout(tick,1000);
   }
  }
  root.setAttribute('aria-busy','true');
 }
 function run(task,{control}={}){
  if(typeof task!=='function')throw Error('An operation callback is required.');
  if(closed)return Promise.reject(Error('This operation view is closed.'));
  if(control&&controls.has(control))return controls.get(control).promise;
  if(!count)previousBusy=root.getAttribute('aria-busy');
  const record=control?{attributes:{'aria-busy':control.getAttribute('aria-busy'),'aria-disabled':control.getAttribute('aria-disabled')}}:null;
  if(record){control.setAttribute('aria-busy','true');control.setAttribute('aria-disabled','true');control.classList.add('phemacast-operation-pending');}
  if(record)controls.set(control,record);
  count++;paint();
  // Feedback is painted before invoking the callback. Synchronous failures and
  // rejected promises share the same cleanup; no operation is retried here.
  const promise=Promise.resolve().then(task).finally(()=>{
   count--;
   if(record&&controls.get(control)===record){controls.delete(control);restore(control,record);}
   paint();
  });
  if(record){record.promise=promise;controls.set(control,record);}
  return promise;
 }
 return {
  run,
  bind(control,action){return (...args)=>run(()=>action.apply(control,args),{control});},
  dispose(){if(closed)return;closed=true;remove();for(const [control,record] of controls)restore(control,record);controls.clear();previousBusy===null?root.removeAttribute('aria-busy'):root.setAttribute('aria-busy',previousBusy);},
  get pending(){return count;}
 };
}
