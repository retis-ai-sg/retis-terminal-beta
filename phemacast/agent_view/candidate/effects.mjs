/* The call's background and noise choice (docs/plans/forum-call-effects.md): its panel, which the container draws itself
 * as it draws its Allow card and its bar, and where the choice is kept. The effects themselves are call-effects.mjs,
 * loaded only when one is on.
 * - The choice is `{background, noise}`: background `none`, `blur`, one of the release's pictures or `own`, and noise
 *   removal on or off (on at first). An own picture is made at most 1280×720 here, as a JPEG.
 * - Both stay on this device (AGENTS.md, Forum call effects): the browser's own storage, or what the container keeps
 *   for its app (`keep`). Never the Terminal's store, the site, Plaza or an agent; the view never sees the picture. */
export const BACKGROUNDS=['morning','bay','study','office','forest','night'];
export const PICTURE_LIMITS={width:1280,height:720,quality:0.82,fileBytes:20*1024*1024,dataChars:600000};
// Too slow: pictures that take more than 60 ms on average over 5 seconds (fewer than about 15 a second can be made). The
// first pictures after a background starts are not counted: MediaPipe readies its model and shaders on them (2 to 5 s
// for the first one in a test browser, then a few ms each).
export const SLOW={windowMs:5000,spanMs:4000,frames:20,averageMs:60,warmFrames:5};
const KEY='phemacast.call.effects',PICTURE_KEY='phemacast.call.effects.picture';
const WORDS={
 title:{en:'Background and noise','zh-Hant':'背景與降噪','zh-Hans':'背景与降噪',ja:'背景とノイズ',es:'Fondo y ruido',fr:'Arrière-plan et bruit'},
 background:{en:'Background','zh-Hant':'背景','zh-Hans':'背景',ja:'背景',es:'Fondo',fr:'Arrière-plan'},
 none:{en:'None','zh-Hant':'無','zh-Hans':'无',ja:'なし',es:'Ninguno',fr:'Aucun'},
 blur:{en:'Blur','zh-Hant':'模糊','zh-Hans':'模糊',ja:'ぼかし',es:'Desenfocar',fr:'Flou'},
 morning:{en:'Morning','zh-Hant':'晨光','zh-Hans':'晨光',ja:'朝の光',es:'Mañana',fr:'Matin'},
 bay:{en:'Bay','zh-Hant':'海灣','zh-Hans':'海湾',ja:'入り江',es:'Bahía',fr:'Baie'},
 study:{en:'Study','zh-Hant':'書房','zh-Hans':'书房',ja:'書斎',es:'Biblioteca',fr:'Bibliothèque'},
 office:{en:'Office','zh-Hant':'辦公室','zh-Hans':'办公室',ja:'オフィス',es:'Oficina',fr:'Bureau'},
 forest:{en:'Forest','zh-Hant':'森林','zh-Hans':'森林',ja:'森',es:'Bosque',fr:'Forêt'},
 night:{en:'Night','zh-Hant':'夜景','zh-Hans':'夜景',ja:'夜景',es:'Noche',fr:'Nuit'},
 own:{en:'Your own picture…','zh-Hant':'自己的圖片…','zh-Hans':'自己的图片…',ja:'自分の画像…',es:'Tu propia imagen…',fr:'Votre propre image…'},
 yours:{en:'Your picture','zh-Hant':'你的圖片','zh-Hans':'你的图片',ja:'あなたの画像',es:'Tu imagen',fr:'Votre image'},
 removeYours:{en:'Remove your picture','zh-Hant':'移除你的圖片','zh-Hans':'移除你的图片',ja:'画像を削除',es:'Quitar tu imagen',fr:'Retirer votre image'},
 noise:{en:'Noise removal','zh-Hant':'降噪','zh-Hans':'降噪',ja:'ノイズ除去',es:'Reducción de ruido',fr:'Réduction du bruit'},
 noiseSwitch:{en:'Remove background noise','zh-Hant':'移除背景噪音','zh-Hans':'移除背景噪音',ja:'背景ノイズを除去',es:'Quitar el ruido de fondo',fr:'Supprimer le bruit de fond'},
 preview:{en:'Turn on your camera to see it here.','zh-Hant':'開啟鏡頭後即可在此預覽。','zh-Hans':'打开相机后即可在此预览。',ja:'カメラをオンにすると、ここで確認できます。',es:'Activa tu cámara para verlo aquí.',fr:'Activez votre caméra pour le voir ici.'},
 battery:{en:'Effects use more battery. If this device can\'t keep up, they turn off by themselves.','zh-Hant':'效果會多用一些電力；裝置跟不上時會自動關閉。','zh-Hans':'效果会多用一些电量；设备跟不上时会自动关闭。',
  ja:'エフェクトはバッテリーを多く使います。デバイスが追いつかないときは自動でオフになります。',es:'Los efectos gastan más batería. Si este dispositivo no puede seguir el ritmo, se apagan solos.',fr:'Les effets consomment plus de batterie. Si cet appareil ne suit pas, ils se désactivent d’eux-mêmes.'},
 done:{en:'Done','zh-Hant':'完成','zh-Hans':'完成',ja:'完了',es:'Listo',fr:'Terminé'},
 cantBackground:{en:'The background can\'t be changed here.','zh-Hant':'此處無法變更背景。','zh-Hans':'此处无法更改背景。',ja:'ここでは背景を変更できません。',es:'Aquí no se puede cambiar el fondo.',fr:'Impossible de changer l’arrière-plan ici.'},
 cantNoise:{en:'Noise can\'t be removed here.','zh-Hant':'此處無法降噪。','zh-Hans':'此处无法降噪。',ja:'ここではノイズを除去できません。',es:'Aquí no se puede quitar el ruido.',fr:'Impossible de supprimer le bruit ici.'},
 slow:{en:'This device is too busy, so the background effect is off.','zh-Hant':'這部裝置太忙，已關閉背景效果。','zh-Hans':'这台设备太忙，已关闭背景效果。',ja:'このデバイスは処理が追いつかないため、背景エフェクトをオフにしました。',
  es:'Este dispositivo está demasiado ocupado, así que el efecto de fondo está desactivado.',fr:'Cet appareil est trop occupé : l’effet d’arrière-plan est désactivé.'},
 noiseOff:{en:'Noise removal couldn\'t start, so it is off.','zh-Hant':'降噪無法啟動，已關閉。','zh-Hans':'降噪无法启动，已关闭。',ja:'ノイズ除去を開始できなかったため、オフにしました。',es:'La reducción de ruido no pudo iniciarse, así que está desactivada.',fr:'La réduction du bruit n’a pas pu démarrer : elle est désactivée.'},
 unchanged:{en:'The background couldn\'t change. Try again or choose another.','zh-Hant':'背景無法更換，請再試一次或選擇其他背景。','zh-Hans':'背景无法更换，请再试一次或选择其他背景。',ja:'背景を変更できませんでした。もう一度試すか、別の背景を選んでください。',es:'No se pudo cambiar el fondo. Inténtalo de nuevo o elige otro.',fr:'Impossible de changer l’arrière-plan. Réessayez ou choisissez-en un autre.'},
 backgroundFailed:{en:'The background couldn\'t start, so your camera stays off. Choose None to show it without one.','zh-Hant':'背景效果無法啟動，鏡頭維持關閉。選擇「無」即可不套用背景開啟鏡頭。','zh-Hans':'背景效果无法启动，相机保持关闭。选择“无”即可不使用背景打开相机。',
  ja:'背景エフェクトを開始できなかったため、カメラはオフのままです。「なし」を選ぶと背景なしで表示できます。',es:'El fondo no pudo iniciarse, así que tu cámara sigue apagada. Elige Ninguno para mostrarla sin fondo.',fr:'L’arrière-plan n’a pas pu démarrer : votre caméra reste éteinte. Choisissez Aucun pour l’afficher sans arrière-plan.'},
 pictureBad:{en:'The picture couldn\'t be read.','zh-Hant':'無法讀取這張圖片。','zh-Hans':'无法读取这张图片。',ja:'画像を読み込めませんでした。',es:'No se pudo leer la imagen.',fr:'Impossible de lire l’image.'},
 loading:{en:'Loading the effects… {0} s','zh-Hant':'正在載入效果… {0} 秒','zh-Hans':'正在加载效果… {0} 秒',ja:'エフェクトを読み込み中… {0} 秒',es:'Cargando los efectos… {0} s',fr:'Chargement des effets… {0} s'}};
export function effectWord(word,locale,...values){
 const code=String(locale||'en'),row=WORDS[word]||{en:word};
 const text=row[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||row.en;
 return text.replace(/\{(\d+)\}/g,(_,i)=>String(values[Number(i)]??''));
}
/** A kept or chosen choice, made safe: an unknown background is none, and noise removal is on unless it was turned off. */
export function effectsChoice(value){
 const background=typeof value?.background==='string'&&(['none','blur','own'].includes(value.background)||BACKGROUNDS.includes(value.background))?value.background:'none';
 return {background,noise:value?.noise!==false};
}
/** What the view may ask of the effects: open the panel, after the person's own press in the view. */
export function effectsRequest(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['open','pressed'].includes(key))||value.open!==true)throw Error('Say open: true to show the background and noise panel.');
 return {open:true};
}
/** A picture's data: address, as this page made it: a JPEG, no larger than the limit. */
export const pictureData=value=>typeof value==='string'&&value.length<=PICTURE_LIMITS.dataChars&&/^data:image\/jpeg;base64,[A-Za-z0-9+/]+=*$/.test(value)?value:null;
/** Where the choice is kept when the container keeps nothing for its app: this browser's own storage. A browser that
 * refuses its storage keeps the choice for this page only. */
export function browserKeep(storage=globalThis.localStorage){
 const read=key=>{try{return storage?.getItem(key)??null;}catch{return null;}};
 const write=(key,value)=>{try{value==null?storage?.removeItem(key):storage?.setItem(key,value);}catch{}};
 return {read:()=>{let choice=null;try{choice=JSON.parse(read(KEY)||'null');}catch{}return {choice:effectsChoice(choice),picture:pictureData(read(PICTURE_KEY))};},
  write:({choice,picture})=>{if(choice)write(KEY,JSON.stringify(effectsChoice(choice)));if(picture!==undefined)write(PICTURE_KEY,pictureData(picture));}};
}
/** The person's own picture, from a file they chose here: fitted inside 1280×720 and made a JPEG on this device. */
export async function ownPicture(file,{createBitmap=globalThis.createImageBitmap,document:doc=globalThis.document}={}){
 if(!file||typeof file.size!=='number'||file.size>PICTURE_LIMITS.fileBytes||!/^image\//.test(file.type||''))throw Error('picture');
 const bitmap=await createBitmap(file);
 try{
  const scale=Math.min(1,PICTURE_LIMITS.width/bitmap.width,PICTURE_LIMITS.height/bitmap.height);
  const canvas=doc.createElement('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
  canvas.getContext('2d').drawImage(bitmap,0,0,canvas.width,canvas.height);
  for(const quality of [PICTURE_LIMITS.quality,0.7,0.55]){const data=pictureData(canvas.toDataURL('image/jpeg',quality));if(data)return data;}
  throw Error('picture');
 }finally{bitmap.close?.();}
}
/** Too slow: each picture's time goes in; true once 5 seconds of pictures average over 60 ms, the first few aside. */
export class Slowness{
 constructor(limits=SLOW){this.limits=limits;this.samples=[];this.seen=0;}
 feed(ms,now=performance.now()){
  const {windowMs,spanMs,frames,averageMs,warmFrames=0}=this.limits;
  if(this.seen++<warmFrames)return false;
  this.samples.push([now,ms]);
  while(this.samples.length&&this.samples[0][0]<now-windowMs)this.samples.shift();
  if(this.samples.length<frames||now-this.samples[0][0]<spanMs)return false;
  return this.samples.reduce((sum,[,took])=>sum+took,0)/this.samples.length>averageMs;
 }
 reset(){this.samples=[];this.seen=0;}
}
const css=(node,style)=>{Object.assign(node.style,style);return node;};
/** The container's own panel. `state()` answers {choice, picture, can, off, loading, since}; `preview()` the person's
 * own camera as sent (a video element) or null; `choose(choice)` and `picture(data|null)` change them; `base` is where the
 * release's pictures are. It draws again when `refresh()` is called, and closes with Done, Esc or `close()`. */
export function effectsPanel({locale,base,state,preview,choose,picture,onClose=()=>{}}){
 const dialog=document.createElement('dialog');dialog.className='pc-call-effects';dialog.setAttribute('aria-label',effectWord('title',locale));
 css(dialog,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',padding:'10px 12px',
  width:'min(468px,92vw)',maxHeight:'90vh',overflow:'auto',boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
 const head=css(document.createElement('h3'),{margin:'0 0 8px',font:'600 14px system-ui,sans-serif'});head.textContent=effectWord('title',locale);
 const note=css(document.createElement('p'),{margin:'0 0 8px',color:'#b3261e'});note.setAttribute('role','status');
 const view=css(document.createElement('div'),{width:'100%',aspectRatio:'16 / 9',background:'#111',borderRadius:'6px',overflow:'hidden',display:'grid',placeItems:'center',color:'#ddd',marginBottom:'8px'});
 const label=(text)=>{const h=css(document.createElement('h4'),{margin:'8px 0 4px',font:'600 12px system-ui,sans-serif'});h.textContent=text;return h;};
 const tiles=css(document.createElement('div'),{display:'grid',gridTemplateColumns:'repeat(5,minmax(0,1fr))',gap:'6px'});
 const file=document.createElement('input');file.type='file';file.accept='image/*';file.hidden=true;
 const noiseRow=css(document.createElement('label'),{display:'flex',gap:'6px',alignItems:'center'});const noise=document.createElement('input');noise.type='checkbox';
 const noiseText=document.createElement('span');noiseRow.append(noise,noiseText);
 const lines=css(document.createElement('p'),{margin:'8px 0 0',color:'GrayText'});
 const done=document.createElement('button');done.type='button';css(done,{font:'inherit',fontWeight:'600',padding:'3px 14px',borderRadius:'6px',cursor:'pointer'});
 const foot=css(document.createElement('div'),{display:'flex',justifyContent:'flex-end',marginTop:'8px'});foot.append(done);
 let shown=null,timer=null,closed=false;
 const close=()=>{if(closed)return;closed=true;clearInterval(timer);shown=null;if(dialog.open)dialog.close();dialog.remove();onClose();};
 done.onclick=close;dialog.oncancel=event=>{event.preventDefault();close();};
 noise.onchange=()=>choose({...state().choice,noise:noise.checked});
 file.onchange=async()=>{const chosen=file.files?.[0];file.value='';if(!chosen)return;
  try{await picture(await ownPicture(chosen));await choose({...state().choice,background:'own'});note.textContent='';}catch{note.textContent=effectWord('pictureBad',locale);}refresh();};
 const tile=(id,text,{image='',remove=false,disabled=false}={})=>{
  const box=css(document.createElement('div'),{position:'relative'});
  const button=document.createElement('button');button.type='button';button.dataset.background=id;button.title=text;button.disabled=disabled;
  const chosen=state().choice.background===id;button.setAttribute('aria-pressed',String(chosen));
  css(button,{display:'block',width:'100%',padding:'0',border:chosen?'2px solid #2f6fdf':'1px solid GrayText',borderRadius:'6px',background:'transparent',color:'inherit',cursor:disabled?'default':'pointer',opacity:disabled?'.45':'1',overflow:'hidden',font:'inherit'});
  const face=css(document.createElement('div'),{aspectRatio:'16 / 9',display:'grid',placeItems:'center',background:'#e8e8e8',color:'#333',fontSize:'18px'});
  if(image){face.style.background='#ccc url("'+image+'") center / cover no-repeat';}
  else if(id==='blur'){face.style.background='radial-gradient(circle at 50% 70%,#7a8a99 0 22%,transparent 23%),radial-gradient(circle at 50% 38%,#7a8a99 0 12%,transparent 13%),linear-gradient(135deg,#c9d6df,#e9e2d3)';face.style.filter='blur(1.5px)';}
  else if(id==='none'){face.textContent='⦸';}
  else if(id==='add'){face.textContent='＋';}
  const name=css(document.createElement('span'),{display:'block',padding:'2px 3px',fontSize:'11px',whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'});name.textContent=text;
  button.append(face,name);box.append(button);
  if(remove){const x=document.createElement('button');x.type='button';x.textContent='×';x.title=x.ariaLabel=effectWord('removeYours',locale);
   css(x,{position:'absolute',top:'2px',right:'2px',width:'18px',height:'18px',lineHeight:'14px',padding:'0',borderRadius:'50%',border:'0',background:'rgba(0,0,0,.6)',color:'#fff',cursor:'pointer',font:'12px system-ui'});
   x.onclick=async event=>{event.stopPropagation();await picture(null);if(state().choice.background==='own')await choose({...state().choice,background:'none'});refresh();};box.append(x);}
  button.onclick=async()=>{if(id==='add'){file.click();return;}await choose({...state().choice,background:id});refresh();};
  return box;
 };
 // `full`: the tiles and the switch too; else only the preview, the note and the lines, which follow the call.
 function refresh(full=true){
  if(closed)return;const now=state(),can=now.can,off=!!can&&!can.background;
  const reason={slow:'slow',noise:'noiseOff',failed:'backgroundFailed',unchanged:'unchanged'}[now.off];if(reason)note.textContent=effectWord(reason,locale);
  const video=preview();
  if(video!==shown){shown=video;view.replaceChildren();if(video){css(video,{width:'100%',height:'100%',objectFit:'cover',transform:'scaleX(-1)'});view.append(video);}}
  if(!video)view.textContent=effectWord('preview',locale);
  if(full){
   tiles.replaceChildren(tile('none',effectWord('none',locale)),tile('blur',effectWord('blur',locale),{disabled:off}),
    ...BACKGROUNDS.map(name=>tile(name,effectWord(name,locale),{image:base+'bg-'+name+'.svg',disabled:off})),
    ...(now.picture?[tile('own',effectWord('yours',locale),{image:now.picture,remove:true,disabled:off})]:[]),tile('add',effectWord('own',locale),{disabled:off}));
   noise.checked=now.choice.noise;noise.disabled=!!can&&!can.noise;noiseText.textContent=effectWord('noiseSwitch',locale);done.textContent=effectWord('done',locale);
  }
  const waits=now.loading?effectWord('loading',locale,Math.floor((Date.now()-now.since)/1000)):'';
  lines.textContent=[waits,off?effectWord('cantBackground',locale):'',can&&!can.noise?effectWord('cantNoise',locale):'',effectWord('battery',locale)].filter(Boolean).join(' ');
 }
 dialog.append(head,note,view,label(effectWord('background',locale)),tiles,file,label(effectWord('noise',locale)),noiseRow,lines,foot);
 document.body.append(dialog);refresh();dialog.showModal();done.focus();
 timer=setInterval(()=>{if(state().loading)refresh(false);},1000);
 return {refresh,close,dialog};
}
