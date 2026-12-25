/** A file a confined view hands the person (D6): a PDF, Word, text, Markdown, CSV, calendar (.ics) or picture of up to 10 MB that the
 * view wrote in the frame (text_file.mjs newFile, writeFile) and offers with saveFile. The container checks it again,
 * asks the person on its own card, and saves it only on their click, as the Terminal's own exports are saved: in a
 * browser it downloads, and the Mac app puts it in Downloads and shows it in Finder. The view learns only that the file
 * was offered, never what the person chose, and one card shows at a time. No path, folder or handle reaches the view.
 * A view that hands over a file somebody attached asks with `open`: the card also shows the file's kind and, for a kind
 * the browser shows safely by itself, Open. Open shows it in the container's own window, never as a page of the
 * container's (no HTML, SVG or script is a kind here), and nothing is ever run. A PDF opens in a new tab; where the
 * app has no tabs it is saved instead.
 * Generic: no agent's names or files. */
const TYPES={'application/pdf':['.pdf'],'application/vnd.openxmlformats-officedocument.wordprocessingml.document':['.docx'],
 'text/plain':['.txt'],'text/markdown':['.md','.markdown'],'text/csv':['.csv'],'text/calendar':['.ics'],'image/png':['.png'],'image/jpeg':['.jpg','.jpeg'],
 'image/webp':['.webp'],
 'image/gif':['.gif'],
 'application/vnd.openxmlformats-officedocument.presentationml.presentation':['.pptx'],
 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':['.xlsx'],
 'application/json':['.json'],
 'application/geo+json':['.geojson'],
 'application/vnd.apache.parquet':['.parquet'],
 'application/zip':['.zip'],
 'application/gzip':['.gz','.tgz'],
 'audio/mpeg':['.mp3'],
 'audio/wav':['.wav'],
 'audio/ogg':['.ogg','.oga'],
 'audio/webm':['.weba','.webm'],
 'audio/mp4':['.m4a','.mp4'],
 'video/mp4':['.mp4'],
 'video/webm':['.webm']};
const SHOWN={'image/png':'img','image/jpeg':'img','image/webp':'img','image/gif':'img','audio/mpeg':'audio','audio/wav':'audio','audio/ogg':'audio','audio/webm':'audio',
 'audio/mp4':'audio','video/mp4':'video','video/webm':'video','text/plain':'text','text/markdown':'text','text/csv':'text','application/json':'text',
 'application/geo+json':'text','application/pdf':'tab'};
export const SAVE_LIMITS={bytes:10*1024*1024,name:160,askMs:120000,textBytes:1024*1024};
const UNSAFE=/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,FOLDERS=/[/\\:]/g;
const WORDS={
 type:{en:'Offer a document, picture, sound, video, data or archive file of a known type, up to 10 MB.',
  'zh-Hant':'請提供 10 MB 以內、已知類型的文件、圖片、聲音、影片、資料或壓縮檔。',
  'zh-Hans':'请提供 10 MB 以内、已知类型的文档、图片、声音、视频、数据或压缩文件。',
  ja:'10 MB までの、既知の種類の文書、画像、音声、動画、データ、圧縮ファイルを渡してください。',
  es:'Ofrece un documento, imagen, sonido, vídeo, archivo de datos o comprimido de un tipo conocido, de hasta 10 MB.',
  fr:'Proposez un document, une image, un son, une vidéo, des données ou une archive d’un type connu, de 10 Mo au plus.'},
 confined:{en:'Only a confined view may offer a file.','zh-Hant':'只有受限畫面可以提供檔案。','zh-Hans':'只有受限画面可以提供文件。',
  ja:'ファイルを渡せるのは制限付きビューだけです。',es:'Solo una vista confinada puede ofrecer un archivo.',fr:'Seule une vue confinée peut proposer un fichier.'},
 busy:{en:'Another file is waiting for your answer.','zh-Hant':'另一個檔案正在等候您的回覆。','zh-Hans':'另一个文件正在等候您的回复。',
  ja:'別のファイルが返答を待っています。',es:'Otro archivo espera tu respuesta.',fr:'Un autre fichier attend votre réponse.'},
 ask:{en:'{view} offers you {name} ({size}).','zh-Hant':'{view} 提供檔案 {name}（{size}）給您。','zh-Hans':'{view} 向您提供文件 {name}（{size}）。',
  ja:'{view} が {name}（{size}）を渡そうとしています。',es:'{view} te ofrece {name} ({size}).',fr:'{view} vous propose {name} ({size}).'},
 askOpen:{en:'{view} offers you {name} ({kind}, {size}). Open only files from people you trust.','zh-Hant':'{view} 提供檔案 {name}（{kind}，{size}）給您。請只開啟您信任的人傳來的檔案。','zh-Hans':'{view} 向您提供文件 {name}（{kind}，{size}）。请只打开您信任的人发来的文件。',ja:'{view} が {name}（{kind}、{size}）を渡そうとしています。信頼できる人のファイルだけを開いてください。',es:'{view} te ofrece {name} ({kind}, {size}). Abre solo archivos de personas en quienes confías.',fr:'{view} vous propose {name} ({kind}, {size}). N’ouvrez que les fichiers de personnes de confiance.'},
 open:{en:'Open','zh-Hant':'開啟','zh-Hans':'打开',ja:'開く',es:'Abrir',fr:'Ouvrir'},
 close:{en:'Close','zh-Hant':'關閉','zh-Hans':'关闭',ja:'閉じる',es:'Cerrar',fr:'Fermer'},
 cut:{en:'Only the start is shown. Save the file to read it all.','zh-Hant':'只顯示開頭。請儲存檔案以閱讀全文。','zh-Hans':'只显示开头。请保存文件以阅读全文。',ja:'冒頭だけを表示しています。全文はファイルを保存して読んでください。',es:'Solo se muestra el principio. Guarda el archivo para leerlo entero.',fr:'Seul le début est affiché. Enregistrez le fichier pour tout lire.'},
 unread:{en:'This file can\'t be shown here. Save it to open it in its own app.','zh-Hant':'此處無法顯示這個檔案。請儲存後用其應用程式開啟。','zh-Hans':'此处无法显示这个文件。请保存后用其应用程序打开。',ja:'ここではこのファイルを表示できません。保存して対応アプリで開いてください。',es:'Este archivo no se puede mostrar aquí. Guárdalo para abrirlo en su aplicación.',fr:'Ce fichier ne peut pas être affiché ici. Enregistrez-le pour l’ouvrir dans son application.'},
 save:{en:'Save','zh-Hant':'儲存','zh-Hans':'保存',ja:'保存',es:'Guardar',fr:'Enregistrer'},
 cancel:{en:'Cancel','zh-Hant':'取消','zh-Hans':'取消',ja:'キャンセル',es:'Cancelar',fr:'Annuler'}};
export function saveWord(word,locale,values={}){
 const code=String(locale||'en'),row=WORDS[word]||{en:word};
 const text=row[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||row.en;
 return text.replace(/\{(\w+)\}/g,(_,key)=>String(values[key]??''));
}
/** The offer the frame sent, checked again here: a Blob of the size and type it says, under a plain name that ends in
 * its type's extension. */
export function fileOffer(value,locale){
 const type=typeof value?.type==='string'?value.type:'',ends=TYPES[type],blob=value?.blob;
 if(!ends||!(blob instanceof Blob)||!Number.isInteger(value?.size)||value.size<1||value.size>SAVE_LIMITS.bytes||blob.size!==value.size)
  throw Error(saveWord('type',locale));
 let name=(typeof value?.name==='string'?value.name:'').replace(UNSAFE,' ').replace(FOLDERS,' ').replace(/^[\s.]+/,'').trim().slice(0,SAVE_LIMITS.name-10);
 if(!ends.some(end=>name.toLowerCase().endsWith(end)))name=(name||'file')+ends[0];
 const open=value.open===true;
 return {name,type,size:value.size,open,shows:open&&Object.hasOwn(SHOWN,type),blob:blob.type===type?blob:new Blob([blob],{type})};
}
// A size as people read it in every language: the number in the viewer's own format, then B, KB or MB (46 B, 1.2 MB).
export const sizeText=(bytes,locale)=>{
 const [unit,value]=bytes<1024?['B',bytes]:bytes<1048576?['KB',bytes/1024]:['MB',bytes/1048576];
 let number;try{number=new Intl.NumberFormat(locale||'en',{maximumFractionDigits:unit==='B'?0:1}).format(value);}
 catch{number=String(Math.round(value*10)/10);}
 return number+' '+unit;
};
/** The container's own card: Save or Cancel, in the page's light or dark scheme. `view` names the window the file comes
 * from, as the container shows it. Answers true or false; no answer in two minutes is a Cancel. */
export function saveCard({view,name,size,locale,open=false,shows=false}){
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='pc-save-file';
  const text=document.createElement('p');
  text.textContent=saveWord(open?'askOpen':'ask',locale,{kind:name.split('.').pop().toUpperCase(),view:String(view||'').replace(UNSAFE,' ').trim().slice(0,120)||'—',name,size:sizeText(size,locale)});
  const yes=document.createElement('button'),no=document.createElement('button');yes.type=no.type='button';
  yes.textContent=saveWord('save',locale);no.textContent=saveWord('cancel',locale);
  Object.assign(dialog.style,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',
   padding:'12px 14px',maxWidth:'min(420px,90vw)',boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
  Object.assign(text.style,{margin:'0 0 10px',lineHeight:'1.4',overflowWrap:'anywhere'});
  const row=document.createElement('div');Object.assign(row.style,{display:'flex',justifyContent:'flex-end',gap:'8px'});
  for(const button of [no,yes])Object.assign(button.style,{font:'inherit',padding:'3px 12px',borderRadius:'6px',cursor:'pointer'});
  yes.style.fontWeight='600';row.append(no,yes);
  if(shows){
   const look=document.createElement('button');look.type='button';look.textContent=saveWord('open',locale);
   Object.assign(look.style,{font:'inherit',padding:'3px 12px',borderRadius:'6px',cursor:'pointer',fontWeight:'600'});yes.style.fontWeight='';
   look.onclick=()=>done('open');row.append(look);
  }
  let timer=null;
  const done=value=>{if(!dialog.isConnected)return;clearTimeout(timer);dialog.close();dialog.remove();resolve(value);};
  timer=setTimeout(()=>done(false),SAVE_LIMITS.askMs);
  yes.onclick=()=>done(true);no.onclick=()=>done(false);dialog.oncancel=event=>{event.preventDefault();done(false);};
  dialog.append(text,row);document.body.append(dialog);dialog.showModal();no.focus();
 });
}
/** Saves it as the Terminal's own exports do: a link with the file's name, clicked by the page right after the person's
 * click on Save. */
export function saveBlob({name,blob}){
 const url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download=name;link.rel='noopener';link.hidden=true;document.body.append(link);link.click();link.remove();
 setTimeout(()=>URL.revokeObjectURL(url),60000);
}
/** Shows a file the person chose to open: a picture, sound, video or plain text in the container's own window, with its
 * name, Save and Close; a PDF in a new tab. Nothing in it is run. */
export function showFile(offer,locale){
 const kind=SHOWN[offer.type],url=URL.createObjectURL(offer.blob),free=()=>setTimeout(()=>URL.revokeObjectURL(url),60000);
 if(kind==='tab'){
  const tab=globalThis.open(url,'_blank');free();
  if(tab)try{tab.opener=null;}catch{}else saveBlob(offer);
  return;
 }
 const dialog=document.createElement('dialog');dialog.className='pc-show-file';
 Object.assign(dialog.style,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',padding:'0',
  width:'min(960px,92vw)',maxWidth:'92vw',height:kind==='audio'?'auto':'min(720px,88vh)',maxHeight:'88vh',boxSizing:'border-box',overflow:'hidden'});
 const page=document.createElement('div'),bar=document.createElement('div'),name=document.createElement('strong'),save=document.createElement('button'),close=document.createElement('button'),body=document.createElement('div');
 Object.assign(page.style,{display:'flex',flexDirection:'column',height:'100%'});
 Object.assign(bar.style,{display:'flex',gap:'8px',alignItems:'center',padding:'8px 10px',borderBottom:'1px solid GrayText'});
 Object.assign(name.style,{flex:'1',minWidth:'0',overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'});name.textContent=offer.name;name.title=offer.name;
 for(const button of [save,close]){button.type='button';Object.assign(button.style,{font:'inherit',padding:'3px 12px',borderRadius:'6px',cursor:'pointer'});}
 save.textContent=saveWord('save',locale);close.textContent=saveWord('close',locale);
 Object.assign(body.style,{flex:'1',minHeight:'0',overflow:'auto',display:'flex',padding:kind==='text'?'0':'8px',boxSizing:'border-box'});
 bar.append(name,save,close);page.append(bar,body);dialog.append(page);
 const plainly=(text)=>{const p=document.createElement('p');p.textContent=text;Object.assign(p.style,{margin:'auto',padding:'16px'});body.replaceChildren(p);};
 if(kind==='text'){
  const pre=document.createElement('pre');Object.assign(pre.style,{margin:'0',padding:'10px',whiteSpace:'pre-wrap',overflowWrap:'anywhere',font:'12px ui-monospace,monospace',flex:'1'});
  body.append(pre);const cut=offer.size>SAVE_LIMITS.textBytes;
  offer.blob.slice(0,SAVE_LIMITS.textBytes).text().then(text=>{pre.textContent=text+(cut?'\n\n'+saveWord('cut',locale):'');},()=>plainly(saveWord('unread',locale)));
 }else{
  const shown=document.createElement(kind);shown.onerror=()=>plainly(saveWord('unread',locale));
  Object.assign(shown.style,{margin:'auto',maxWidth:'100%',maxHeight:'100%',objectFit:'contain'});
  if(kind==='img')shown.alt=offer.name;else{shown.controls=true;shown.preload='metadata';if(kind==='audio')shown.style.width='100%';}
  shown.src=url;body.append(shown);
 }
 const done=()=>{if(!dialog.isConnected)return;dialog.close();dialog.remove();free();};
 save.onclick=()=>saveBlob(offer);close.onclick=done;dialog.oncancel=event=>{event.preventDefault();done();};
 document.body.append(dialog);dialog.showModal();close.focus();
}
