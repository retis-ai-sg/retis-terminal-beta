/* Local Chat's answers as Markdown (F6, Local Chat walk, 2026-12-08): headings, paragraphs, bold, italic, struck text,
   inline code and code blocks, lists (nested), quotes, rules, tables and links. A model's text is data: `parse` reads it
   into a tree of blocks and runs of text, and `draw` builds elements from that tree with createElement and text nodes
   only, so no HTML a model writes (a <script>, an <img onerror>, a style) ever becomes markup; it shows as the text it
   is. A link opens only through the Terminal (phemacastAgentView.openLink, http and https only), never in the view.
   An answer still being written is drawn again as it grows: an unclosed code block runs to its end, and an unclosed
   ** or ` shows as written.
   It makes only the elements the Terminal's confined frame draws (TAGS, the list in
   phemacast/agent_view/confined/surface.mjs): headings are h3 and h4, and struck text, rules and quotes are spans and
   divs. The frame refuses any other element, and that refusal once stopped a new conversation's answer (F17,
   2026-12-09). */
(()=>{
'use strict';
const DEPTH=8;  // the deepest a quote or list nests, and inline runs inside runs
const FENCE=/^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$/;
const HEADING=/^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$/;
const RULE=/^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
const QUOTE=/^ {0,3}>\s?(.*)$/;
const ITEM=/^( *)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const TABLE_RULE=/^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
// Inline runs, earliest first; at the same place the earlier kind wins (** before *).
const INLINE=[
 ['code',/(`+)([^`]|[^`][\s\S]*?[^`])\1(?!`)/g],
 ['escape',/\\([!-/:-@[-`{-~])/g],
 ['link',/\[([^[\]\n]+)\]\(\s*<?([^\s()<>]+)>?(?:\s+"[^"\n]*")?\s*\)/g],
 ['both',/\*\*\*(?=\S)([\s\S]*?\S)\*\*\*/g],
 ['strong',/\*\*(?=\S)([\s\S]*?\S)\*\*/g],
 ['del',/~~(?=\S)([\s\S]*?\S)~~/g],
 ['em',/\*(?=[^\s*])([\s\S]*?[^\s*])\*/g],
];
const lead=line=>line.length-line.trimStart().length;

function cells(line){
 let text=line.trim();
 if(text.startsWith('|'))text=text.slice(1);
 if(text.endsWith('|')&&!text.endsWith('\\|'))text=text.slice(0,-1);
 const out=[];let cell='';
 for(let i=0;i<text.length;i++){
  const ch=text[i];
  if(ch==='\\'&&text[i+1]==='|'){cell+='|';i++;}
  else if(ch==='|'){out.push(cell.trim());cell='';}
  else cell+=ch;
 }
 out.push(cell.trim());
 return out;
}
function tableAt(lines,i){
 if(!lines[i].includes('|')||i+1>=lines.length||!TABLE_RULE.test(lines[i+1])||!lines[i+1].includes('-'))return null;
 const head=cells(lines[i]),rule=cells(lines[i+1]);
 return head.length>1&&rule.length===head.length?{head,rule}:null;
}
function startsBlock(lines,i){
 const line=lines[i];
 return FENCE.test(line)||HEADING.test(line)||RULE.test(line)||QUOTE.test(line)||ITEM.test(line)||!!tableAt(lines,i);
}

/** Markdown text -> blocks: {type: heading|paragraph|code|quote|list|table|rule, ...}. */
function parse(text,depth=0){
 const lines=String(text??'').replace(/\r\n?/g,'\n').split('\n');
 const blocks=[];let i=0,m;
 while(i<lines.length){
  const line=lines[i];
  if(!line.trim()){i++;continue;}
  if((m=FENCE.exec(line))){
   const close=new RegExp('^ {0,3}'+(m[1][0]==='`'?'`':'~')+'{'+m[1].length+',}\\s*$'),body=[];
   i++;
   while(i<lines.length&&!close.test(lines[i])){body.push(lines[i]);i++;}
   i++;  // its closing fence, or the end of an answer still being written
   blocks.push({type:'code',lang:m[2]||'',text:body.join('\n')});continue;
  }
  if((m=HEADING.exec(line))){blocks.push({type:'heading',level:m[1].length,inline:inline(m[2])});i++;continue;}
  if(RULE.test(line)){blocks.push({type:'rule'});i++;continue;}
  if(QUOTE.test(line)){
   const body=[];
   while(i<lines.length&&lines[i].trim()&&(m=QUOTE.exec(lines[i]))){body.push(m[1]);i++;}
   blocks.push(depth<DEPTH?{type:'quote',children:parse(body.join('\n'),depth+1)}:{type:'paragraph',inline:inline(body.join('\n'))});
   continue;
  }
  if(ITEM.test(line)){const [list,next]=parseList(lines,i,depth);blocks.push(list);i=next;continue;}
  const table=tableAt(lines,i);
  if(table){
   const aligns=table.rule.map(c=>c.startsWith(':')&&c.endsWith(':')?'center':c.endsWith(':')?'right':'');
   i+=2;
   const rows=[];
   while(i<lines.length&&lines[i].trim()&&lines[i].includes('|')){rows.push(cells(lines[i]));i++;}
   blocks.push({type:'table',aligns,head:table.head.map(c=>inline(c)),rows:rows.map(row=>table.head.map((_,k)=>inline(row[k]??'')))});
   continue;
  }
  const body=[line];i++;
  while(i<lines.length&&lines[i].trim()&&!startsBlock(lines,i)){body.push(lines[i]);i++;}
  blocks.push({type:'paragraph',inline:inline(body.join('\n'))});
 }
 return blocks;
}
function parseList(lines,start,depth){
 const first=ITEM.exec(lines[start]),indent=first[1].length,ordered=/\d/.test(first[2]);
 const list={type:'list',ordered,start:ordered?parseInt(first[2],10):1,items:[]};
 const mine=line=>{const m=ITEM.exec(line);return m&&m[1].length===indent&&/\d/.test(m[2])===ordered?m:null;};
 let i=start;
 while(i<lines.length){
  let m=mine(lines[i]);
  if(!m){
   // A blank line before another item of this list keeps the list going; anything else ends it.
   let j=i;while(j<lines.length&&!lines[j].trim())j++;
   if(j>i&&j<lines.length&&mine(lines[j])){i=j;continue;}
   break;
  }
  const width=m[1].length+m[2].length+1,body=[m[3]];
  i++;
  while(i<lines.length){
   const line=lines[i];
   if(!line.trim()){
    // Blank lines inside an item: only when its next line is still indented past the marker.
    let j=i;while(j<lines.length&&!lines[j].trim())j++;
    if(j<lines.length&&lead(lines[j])>indent){while(i<j){body.push('');i++;}continue;}
    break;
   }
   if(lead(line)>indent){body.push(line.slice(Math.min(lead(line),width)));i++;continue;}
   if(!startsBlock(lines,i)){body.push(line);i++;continue;}  // the item's paragraph, carried on
   break;
  }
  list.items.push(depth<DEPTH?parse(body.join('\n'),depth+1):[{type:'paragraph',inline:inline(body.join(' '))}]);
 }
 return [list,i];
}

/** A line's text -> runs: {type: text|code|strong|em|del|link, text | children, href}. */
function inline(text,depth=0){
 text=String(text??'');
 const out=[],next=INLINE.map(()=>undefined);
 const push=value=>{if(!value)return;const last=out[out.length-1];if(last&&last.type==='text')last.text+=value;else out.push({type:'text',text:value});};
 let at=0;
 while(at<text.length){
  // Each kind's next run from here; one found before stays found until it is passed (no search is repeated).
  let best=-1;
  for(let k=0;k<INLINE.length;k++){
   if(next[k]===undefined||(next[k]&&next[k].index<at)){const pattern=INLINE[k][1];pattern.lastIndex=at;next[k]=pattern.exec(text);}
   if(next[k]&&(best<0||next[k].index<next[best].index))best=k;
  }
  if(best<0){push(text.slice(at));break;}
  const m=next[best],type=INLINE[best][0];
  push(text.slice(at,m.index));
  if(type==='code')out.push({type:'code',text:m[2].length>2&&m[2].startsWith(' ')&&m[2].endsWith(' ')?m[2].slice(1,-1):m[2]});
  else if(type==='escape')push(m[1]);
  else if(depth>=DEPTH)push(m[0]);
  else if(type==='link')out.push({type:'link',href:m[2],children:inline(m[1],depth+1)});
  else if(type==='both')out.push({type:'strong',children:[{type:'em',children:inline(m[1],depth+1)}]});
  else out.push({type,children:inline(m[1],depth+1)});
  at=m.index+m[0].length;
 }
 return out;
}

// ---- drawing: elements and text nodes only ---------------------------------------------------------------------------
// Every element `draw` makes; each is one the confined frame draws.
const TAGS=Object.freeze(['h3','h4','p','span','strong','em','code','pre','div','ul','ol','li','table','thead','tbody','tr','th','td']);
function make(doc,tag,cls){const node=doc.createElement(tag);if(cls)node.className=cls;return node;}
function drawRuns(runs,doc,parent,openLink){
 for(const run of runs){
  if(run.type==='text'){parent.append(doc.createTextNode(run.text));continue;}
  if(run.type==='code'){const code=make(doc,'code','lc-md-code');code.textContent=run.text;parent.append(code);continue;}
  if(run.type==='link'){
   const web=/^https?:\/\/[^\s]+$/i.test(run.href),link=make(doc,'span',web?'lc-md-link':'');
   drawRuns(run.children,doc,link,openLink);
   if(web){
    link.title=run.href;
    if(typeof openLink==='function'){
     const go=()=>openLink(run.href);
     link.setAttribute('role','link');link.tabIndex=0;link.onclick=go;
     link.addEventListener('keydown',event=>{if(event.key==='Enter')go();});
    }
   }
   parent.append(link);continue;
  }
  const node=make(doc,{strong:'strong',em:'em'}[run.type]||'span',run.type==='del'?'lc-md-del':'');
  drawRuns(run.children||[],doc,node,openLink);parent.append(node);
 }
}
function drawBlocks(blocks,doc,parent,openLink){
 for(const block of blocks){
  // A # heading is h3 and every deeper one h4; its class keeps its level's size.
  if(block.type==='heading'){const h=make(doc,block.level===1?'h3':'h4','lc-md-h lc-md-h'+block.level);drawRuns(block.inline,doc,h,openLink);parent.append(h);}
  else if(block.type==='paragraph'){const p=make(doc,'p');drawRuns(block.inline,doc,p,openLink);parent.append(p);}
  else if(block.type==='code'){const pre=make(doc,'pre','lc-md-pre'),code=make(doc,'code');code.textContent=block.text;pre.append(code);parent.append(pre);}
  else if(block.type==='rule'){const rule=make(doc,'div','lc-md-rule');rule.setAttribute('role','separator');parent.append(rule);}
  else if(block.type==='quote'){const quote=make(doc,'div','lc-md-quote');drawBlocks(block.children,doc,quote,openLink);parent.append(quote);}
  else if(block.type==='list'){
   const list=make(doc,block.ordered?'ol':'ul');
   if(block.ordered&&block.start!==1)list.setAttribute('start',String(block.start));
   for(const item of block.items){
    const li=make(doc,'li');  // list-detail: none, a list inside an answer's text, not a list of items to choose
    // A short item is its text; a longer one keeps its paragraphs and lists.
    if(item.length===1&&item[0].type==='paragraph')drawRuns(item[0].inline,doc,li,openLink);
    else drawBlocks(item,doc,li,openLink);
    list.append(li);
   }
   parent.append(list);
  }
  else if(block.type==='table'){
   const box=make(doc,'div','lc-md-table'),table=make(doc,'table'),head=make(doc,'thead'),body=make(doc,'tbody');
   const row=(cells,tag)=>{
    const tr=make(doc,'tr');  // list-detail: none, a table inside an answer's text
    cells.forEach((runs,k)=>{const cell=make(doc,tag,block.aligns[k]?'lc-md-'+block.aligns[k]:'');drawRuns(runs,doc,cell,openLink);tr.append(cell);});
    return tr;
   };
   head.append(row(block.head,'th'));
   for(const cells of block.rows)body.append(row(cells,'td'));  // list-detail: none, the rows of an answer's table
   table.append(head,body);box.append(table);parent.append(box);
  }
 }
}
/** Draw `text` as Markdown into `node` (its children are replaced). `openLink(url)` opens an http or https link. */
function draw(node,text,{openLink}={}){
 const doc=node.ownerDocument||globalThis.document;
 node.replaceChildren();
 drawBlocks(parse(text),doc,node,openLink);
 return node;
}
globalThis.phemacastLocalChatMarkdown=Object.freeze({parse,inline,draw,TAGS});
})();
