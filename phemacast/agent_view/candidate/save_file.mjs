/** A file a confined view hands the person (D6): a PDF, Word, text, Markdown, CSV, calendar (.ics) or picture of up to 10 MB that the
 * view wrote in the frame (text_file.mjs newFile, writeFile) and offers with saveFile. The container checks it again,
 * asks the person on its own card, and saves it only on their click, as the Terminal's own exports are saved: in a
 * browser it downloads, and the Mac app puts it in Downloads and shows it in Finder. The view learns only that the file
 * was offered, never what the person chose, and one card shows at a time. No path, folder or handle reaches the view.
 * Generic: no agent's names or files. */
const TYPES={'application/pdf':['.pdf'],'application/vnd.openxmlformats-officedocument.wordprocessingml.document':['.docx'],
 'text/plain':['.txt'],'text/markdown':['.md','.markdown'],'text/csv':['.csv'],'text/calendar':['.ics'],'image/png':['.png'],'image/jpeg':['.jpg','.jpeg'],
 'image/webp':['.webp']};
export const SAVE_LIMITS={bytes:10*1024*1024,name:160,askMs:120000};
const UNSAFE=/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,FOLDERS=/[/\\:]/g;
const WORDS={
 type:{en:'Offer a PDF, Word (.docx), text, Markdown, CSV, calendar (.ics), PNG, JPEG or WebP file of up to 10 MB.',
  'zh-Hant':'請提供 10 MB 以內的 PDF、Word（.docx）、文字、Markdown、CSV、行事曆（.ics）、PNG、JPEG 或 WebP 檔案。',
  'zh-Hans':'请提供 10 MB 以内的 PDF、Word（.docx）、文本、Markdown、CSV、日历（.ics）、PNG、JPEG 或 WebP 文件。',
  ja:'10 MB までの PDF、Word（.docx）、テキスト、Markdown、CSV、カレンダー（.ics）、PNG、JPEG、WebP ファイルを渡してください。',
  es:'Ofrece un archivo PDF, Word (.docx), de texto, Markdown, CSV, de calendario (.ics), PNG, JPEG o WebP de hasta 10 MB.',
  fr:'Proposez un fichier PDF, Word (.docx), texte, Markdown, CSV, agenda (.ics), PNG, JPEG ou WebP de 10 Mo au plus.'},
 confined:{en:'Only a confined view may offer a file.','zh-Hant':'只有受限畫面可以提供檔案。','zh-Hans':'只有受限画面可以提供文件。',
  ja:'ファイルを渡せるのは制限付きビューだけです。',es:'Solo una vista confinada puede ofrecer un archivo.',fr:'Seule une vue confinée peut proposer un fichier.'},
 busy:{en:'Another file is waiting for your answer.','zh-Hant':'另一個檔案正在等候您的回覆。','zh-Hans':'另一个文件正在等候您的回复。',
  ja:'別のファイルが返答を待っています。',es:'Otro archivo espera tu respuesta.',fr:'Un autre fichier attend votre réponse.'},
 ask:{en:'{view} offers you {name} ({size}).','zh-Hant':'{view} 提供檔案 {name}（{size}）給您。','zh-Hans':'{view} 向您提供文件 {name}（{size}）。',
  ja:'{view} が {name}（{size}）を渡そうとしています。',es:'{view} te ofrece {name} ({size}).',fr:'{view} vous propose {name} ({size}).'},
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
 return {name,type,size:value.size,blob:blob.type===type?blob:new Blob([blob],{type})};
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
export function saveCard({view,name,size,locale}){
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='pc-save-file';
  const text=document.createElement('p');
  text.textContent=saveWord('ask',locale,{view:String(view||'').replace(UNSAFE,' ').trim().slice(0,120)||'—',name,size:sizeText(size,locale)});
  const yes=document.createElement('button'),no=document.createElement('button');yes.type=no.type='button';
  yes.textContent=saveWord('save',locale);no.textContent=saveWord('cancel',locale);
  Object.assign(dialog.style,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',
   padding:'12px 14px',maxWidth:'min(420px,90vw)',boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
  Object.assign(text.style,{margin:'0 0 10px',lineHeight:'1.4',overflowWrap:'anywhere'});
  const row=document.createElement('div');Object.assign(row.style,{display:'flex',justifyContent:'flex-end',gap:'8px'});
  for(const button of [no,yes])Object.assign(button.style,{font:'inherit',padding:'3px 12px',borderRadius:'6px',cursor:'pointer'});
  yes.style.fontWeight='600';row.append(no,yes);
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
