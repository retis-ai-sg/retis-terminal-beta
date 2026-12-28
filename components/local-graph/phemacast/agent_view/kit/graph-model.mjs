/** A graph to explore, Neo4j Browser style (plan: docs/plans/graph-view.md): which nodes are shown, expanding and
 * collapsing a node's neighbours, finding by label or property, and the style each label and relationship type is
 * drawn with. It holds the shape graph-formats.mjs reads ({directed, nodes, relationships}) and draws nothing itself.
 *
 * Like the Neo4j Browser it shows at most INITIAL_NODES nodes at first, picked from the best connected outwards, and an
 * expand adds at most EXPAND_LIMIT of a node's hidden neighbours (the view may pass other limits, the person's
 * settings); MAX_SHOWN bounds what is drawn at once. A relationship can be hidden on its own, and snapshot() and
 * restore() give the view one step of undo. No DOM, no imports: it runs in the confined frame and in Node for its
 * tests.
 */
export const INITIAL_NODES=300;
export const EXPAND_LIMIT=100;
export const MAX_SHOWN=1000;
export const COLORS=12;
export const SIZES={S:14,M:20,L:27,XL:35};
export const WIDTHS={S:1,M:2,L:3.5};
const CAPTION_KEYS=['name','title','caption','label','displayName','display_name','username','text','value'];
export const ID_CAPTION='<id>';
export const TYPE_CAPTION='<type>';
// The label graph-formats.mjs gives a node its file names none for (DEFAULT_LABEL there).
const PLACEHOLDER='Node';

const lower=value=>String(value??'').toLowerCase();
/** The characters a monospaced text table gives two columns: East Asian wide and fullwidth ones (Chinese, Japanese,
 * Korean) and emoji. */
export const WIDE=/[ᄀ-ᅟ⺀-〾ぁ-㏿㐀-䶿一-鿿ꀀ-꓏ꥠ-꥿가-힣豈-﫿︐-︙︰-﹯＀-｠￠-￦]|[\u{1F300}-\u{1F64F}\u{1F680}-\u{1F6FF}\u{1F900}-\u{1F9FF}\u{20000}-\u{3FFFD}]/u;
/** How many columns `text` takes in a monospaced text table. */
export function textWidth(text){let width=0;for(const ch of String(text??''))width+=WIDE.test(ch)?2:1;return width;}
export function valueText(value){
 if(value==null)return '';
 if(Array.isArray(value))return value.map(valueText).join(', ');
 if(typeof value==='object')return Object.entries(value).map(([key,item])=>key+': '+valueText(item)).join(', ');
 return String(value);
}

export class GraphModel{
 constructor(graph,{styles}={}){
  this.directed=graph?.directed!==false;
  this.nodes=new Map();this.relationships=new Map();this.links=new Map();
  this.order=[];this.labelOrder=[];this.typeOrder=[];
  this.shown=new Set();this.expanded=new Map();this.pinned=new Set();this.hiddenRelationships=new Set();
  this.selected=null;this.matches=null;this.onlyMatches=false;this.query='';
  // `order`: the labels a node with several is drawn by first, most recently chosen first (the Neo4j Browser's label
  // order); a node none of them names is drawn by its own first label.
  const kept=styles&&typeof styles==='object'?styles:{};
  this.styles={labels:{...(kept.labels||{})},types:{...(kept.types||{})},order:Array.isArray(kept.order)?kept.order.filter(label=>typeof label==='string').slice(0,50):[]};
  this.add(graph);
 }
 /** Add nodes and relationships (a file merged in, or neighbours a store answered with); returns the new node ids. */
 add(graph){
  const added=[];
  for(const node of graph?.nodes||[]){
   const id=String(node.id);const found=this.nodes.get(id);
   if(found){
    // A file merged in may name a node only as a relationship's end, with the placeholder label: it never joins a real
    // label, and a real label replaces it.
    for(const label of node.labels||[]){
     if(found.labels.includes(label)||(label===PLACEHOLDER&&found.labels.length))continue;
     if(found.labels.length===1&&found.labels[0]===PLACEHOLDER)found.labels.length=0;
     found.labels.push(label);if(!this.labelOrder.includes(label))this.labelOrder.push(label);
    }
    Object.assign(found.properties,node.properties||{});if(node.complete)found.complete=true;continue;
   }
   const item={id,labels:(node.labels||[]).slice(),properties:{...(node.properties||{})}};
   if(node.at)item.at=node.at;if(node.complete===false)item.complete=false;
   this.nodes.set(id,item);this.links.set(id,new Set());this.order.push(id);added.push(id);
   for(const label of item.labels)if(!this.labelOrder.includes(label))this.labelOrder.push(label);
  }
  for(const relationship of graph?.relationships||[]){
   const id=String(relationship.id);
   if(this.relationships.has(id)||!this.nodes.has(relationship.source)||!this.nodes.has(relationship.target))continue;
   const item={id,type:relationship.type,source:String(relationship.source),target:String(relationship.target),properties:{...(relationship.properties||{})}};
   this.relationships.set(id,item);this.links.get(item.source).add(id);this.links.get(item.target).add(id);
   if(!this.typeOrder.includes(item.type))this.typeOrder.push(item.type);
  }
  return added;
 }
 degree(id){return this.links.get(id)?.size||0;}
 neighbours(id){const out=new Set();for(const rid of this.links.get(id)||[]){const r=this.relationships.get(rid);out.add(r.source===id?r.target:r.source);}out.delete(id);return out;}
 /** The nodes shown at first: from the best connected node outwards, component by component. A graph shown afresh
 * shows its hidden relationships again, and keeps only the pins and the choice that are still shown. */
 showInitial(limit=INITIAL_NODES){
  this.shown=new Set();this.expanded=new Map();this.hiddenRelationships=new Set();
  limit=Math.max(1,Math.min(MAX_SHOWN,Math.floor(Number(limit))||INITIAL_NODES));
  const ranked=this.order.slice().sort((a,b)=>this.degree(b)-this.degree(a));
  for(const start of ranked){
   if(this.shown.size>=limit)break;
   if(this.shown.has(start))continue;
   const queue=[start];this.shown.add(start);
   while(queue.length&&this.shown.size<limit){
    const id=queue.shift();
    const next=[...this.neighbours(id)].filter(other=>!this.shown.has(other)).sort((a,b)=>this.degree(b)-this.degree(a));
    for(const other of next){if(this.shown.size>=limit)break;this.shown.add(other);queue.push(other);}
   }
  }
  for(const id of [...this.pinned])if(!this.shown.has(id))this.pinned.delete(id);
  if(this.selected&&!this.isShown(this.selected.kind,this.selected.id))this.selected=null;
  return this.shown.size;
 }
 /** The relationships drawn: both ends shown, and not hidden on its own. */
 shownRelationships(){
  const out=[];for(const relationship of this.relationships.values())if(this.shown.has(relationship.source)&&this.shown.has(relationship.target)&&!this.hiddenRelationships.has(relationship.id))out.push(relationship);return out;
 }
 isShown(kind,id){
  if(kind==='node')return this.shown.has(id);
  const r=this.relationships.get(id);return !!r&&this.shown.has(r.source)&&this.shown.has(r.target)&&!this.hiddenRelationships.has(id);
 }
 hiddenNeighbours(id){let count=0;for(const other of this.neighbours(id))if(!this.shown.has(other))count+=1;return count;}
 /** A node's relationships hidden on their own while both their ends are shown. */
 hiddenLinks(id){let count=0;for(const rid of this.links.get(id)||[]){const r=this.relationships.get(rid);if(this.hiddenRelationships.has(rid)&&this.shown.has(r.source)&&this.shown.has(r.target))count+=1;}return count;}
 isExpanded(id){return this.expanded.has(id);}
 /** Show a node's hidden neighbours (at most `limit`, best connected first) and its relationships hidden on their
 * own; returns the ids added. */
 expand(id,limit=EXPAND_LIMIT){
  if(!this.nodes.has(id))return [];
  const room=Math.max(0,MAX_SHOWN-this.shown.size);
  const hidden=[...this.neighbours(id)].filter(other=>!this.shown.has(other)).sort((a,b)=>this.degree(b)-this.degree(a)).slice(0,Math.min(Math.max(1,Math.floor(Number(limit))||EXPAND_LIMIT),room));
  for(const other of hidden)this.shown.add(other);
  for(const rid of this.links.get(id)||[])this.hiddenRelationships.delete(rid);
  this.expanded.set(id,[...(this.expanded.get(id)||[]),...hidden]);
  return hidden;
 }
 /** Hide what expanding the node showed, unless something else still holds it (pinned, chosen, linked to another
 * shown node, or shown by another expand); returns the ids hidden. `kept`, when given, gets each node the expand showed
 * that stays, with why: {id, why: 'pinned' | 'chosen' | 'expanded' (another expand showed it) | 'linked'}, so the
 * view can say why a collapse hid less than the expand showed. */
 collapse(id,kept=null){
  const removed=[];const added=this.expanded.get(id)||[];this.expanded.delete(id);
  const held=new Set([...this.expanded.values()].flat());
  for(const other of added){
   if(!this.shown.has(other))continue;
   const why=this.pinned.has(other)?'pinned':(this.selected?.kind==='node'&&this.selected.id===other)?'chosen':held.has(other)?'expanded':null;
   if(why){kept?.push({id:other,why});continue;}
   // What its own expand showed doesn't hold it: that goes with it.
   const own=new Set(this.expanded.get(other)||[]);
   const linked=[...this.neighbours(other)].some(next=>next!==id&&this.shown.has(next)&&!added.includes(next)&&!own.has(next));
   if(linked){kept?.push({id:other,why:'linked'});continue;}
   if(this.expanded.has(other))removed.push(...this.collapse(other));
   this.shown.delete(other);removed.push(other);
  }
  if(this.selected?.kind==='relationship'&&!this.isShown('relationship',this.selected.id))this.selected=null;
  return removed;
 }
 hide(id){if(!this.shown.has(id))return false;this.shown.delete(id);this.pinned.delete(id);this.expanded.delete(id);if(this.selected?.kind==='node'&&this.selected.id===id)this.selected=null;return true;}
 /** Hide one relationship, its ends staying; expanding either end shows it again. */
 hideRelationship(id){
  if(!this.isShown('relationship',id))return false;
  this.hiddenRelationships.add(id);
  if(this.selected?.kind==='relationship'&&this.selected.id===id)this.selected=null;
  return true;
 }
 /** What is shown, expanded, pinned, hidden and chosen, for one step of undo. */
 snapshot(){
  return {shown:new Set(this.shown),expanded:new Map([...this.expanded].map(([id,ids])=>[id,ids.slice()])),pinned:new Set(this.pinned),
   hiddenRelationships:new Set(this.hiddenRelationships),selected:this.selected?{...this.selected}:null};
 }
 restore(snapshot){
  if(!snapshot)return false;
  this.shown=new Set([...snapshot.shown].filter(id=>this.nodes.has(id)));
  this.expanded=new Map([...snapshot.expanded].map(([id,ids])=>[id,ids.slice()]));
  this.pinned=new Set([...snapshot.pinned].filter(id=>this.shown.has(id)));
  this.hiddenRelationships=new Set(snapshot.hiddenRelationships);
  this.selected=snapshot.selected&&this.isShown(snapshot.selected.kind,snapshot.selected.id)?{...snapshot.selected}:null;
  return true;
 }
 show(ids){let count=0;for(const id of ids){if(this.shown.size>=MAX_SHOWN)break;if(this.nodes.has(id)&&!this.shown.has(id)){this.shown.add(id);count+=1;}}return count;}

 // ---- labels, types and their styles ------------------------------------------------------------------------------
 labelCounts(){const counts=new Map(this.labelOrder.map(label=>[label,0]));for(const node of this.nodes.values())for(const label of node.labels)counts.set(label,(counts.get(label)||0)+1);return [...counts].map(([label,count])=>({label,count})).filter(row=>row.count);}
 typeCounts(){const counts=new Map(this.typeOrder.map(type=>[type,0]));for(const r of this.relationships.values())counts.set(r.type,(counts.get(r.type)||0)+1);return [...counts].map(([type,count])=>({type,count})).filter(row=>row.count);}
 /** The label a node is drawn by: the first of its labels in the label order, else its own first. */
 labelOf(node){
  if(node.labels.length>1)for(const label of this.styles.order)if(node.labels.includes(label))return label;
  return node.labels[0]||'';
 }
 /** Whether some node carries this label with another, so the label order decides how it is drawn. */
 sharesNodes(label){for(const node of this.nodes.values())if(node.labels.length>1&&node.labels.includes(label))return true;return false;}
 propertyKeys(kind,name){
  const keys=new Set();
  if(kind==='label'){for(const node of this.nodes.values())if(node.labels.includes(name))for(const key of Object.keys(node.properties))keys.add(key);}
  else for(const r of this.relationships.values())if(r.type===name)for(const key of Object.keys(r.properties))keys.add(key);
  return [...keys].slice(0,60);
 }
 labelStyle(label){
  const kept=this.styles.labels[label]||{};
  const index=Math.max(0,this.labelOrder.indexOf(label));
  return {color:Number.isInteger(kept.color)?kept.color%COLORS:index%COLORS,size:SIZES[kept.size]?kept.size:'M',caption:typeof kept.caption==='string'?kept.caption:this.defaultCaption(label),
   first:this.styles.order.includes(label)};
 }
 typeStyle(type){
  const kept=this.styles.types[type]||{};
  return {color:Number.isInteger(kept.color)?kept.color%COLORS:null,width:WIDTHS[kept.width]?kept.width:'M',caption:typeof kept.caption==='string'?kept.caption:TYPE_CAPTION};
 }
 defaultCaption(label){
  const keys=this.propertyKeys('label',label);
  for(const key of CAPTION_KEYS){const found=keys.find(item=>lower(item)===lower(key));if(found)return found;}
  const text=[...this.nodes.values()].find(node=>node.labels.includes(label)&&Object.entries(node.properties).some(([,value])=>typeof value==='string'&&value));
  const key=text&&Object.entries(text.properties).find(([,value])=>typeof value==='string'&&value);
  return key?key[0]:ID_CAPTION;
 }
 /** Change a label's or type's style; returns the style it had, for an undo. */
 setStyle(kind,name,change){
  const bucket=kind==='type'?this.styles.types:this.styles.labels;
  const before=kind==='type'?this.typeStyle(name):this.labelStyle(name);
  const next={...(bucket[name]||{})};
  // null gives the colour back to the default (a relationship type's grey): the undo of a first colour change.
  if(change.color===null)delete next.color;else if(change.color!==undefined)next.color=Number(change.color);
  if(change.size!==undefined&&kind!=='type')next.size=change.size;
  if(change.width!==undefined&&kind==='type')next.width=change.width;
  if(change.caption!==undefined)next.caption=change.caption;
  // first: a node with several labels is drawn by this one first (it goes to the front of the label order), or no
  // longer (it leaves the order).
  if(change.first!==undefined&&kind!=='type'){
   this.styles.order=this.styles.order.filter(label=>label!==name);
   if(change.first)this.styles.order.unshift(name);
  }
  bucket[name]=next;
  return before;
 }
 caption(node){
  const style=this.labelStyle(this.labelOf(node));
  if(style.caption===ID_CAPTION)return node.id;
  const value=node.properties[style.caption];
  return value==null||value===''?node.id:valueText(value);
 }
 relationshipCaption(r){
  const style=this.typeStyle(r.type);
  if(style.caption===TYPE_CAPTION)return r.type;
  const value=r.properties[style.caption];
  return value==null||value===''?r.type:valueText(value);
 }
 radius(node){return SIZES[this.labelStyle(this.labelOf(node)).size];}

 // ---- finding --------------------------------------------------------------------------------------------------------
 /** Find nodes and relationships (parseFind's syntax). Returns {nodes, relationships} as sets of ids; an empty query
 * clears the find. */
 find(text,{only=false}={}){
  this.query=String(text||'').trim();this.onlyMatches=!!only&&!!this.query;
  if(!this.query){this.matches=null;this.onlyMatches=false;return null;}
  const criteria=parseFind(this.query);
  const nodeCriteria=criteria.labels.length||criteria.words.length||(criteria.props.length&&!criteria.types.length);
  const relationshipCriteria=criteria.types.length||(criteria.words.length&&!criteria.labels.length)||(criteria.props.length&&!criteria.labels.length&&criteria.types.length);
  const nodes=new Set(),relationships=new Set();
  if(nodeCriteria)for(const node of this.nodes.values())if(nodeMatches(node,criteria,this))nodes.add(node.id);
  if(relationshipCriteria)for(const r of this.relationships.values())if(relationshipMatches(r,criteria,this))relationships.add(r.id);
  if(criteria.labels.length&&criteria.types.length){
   for(const id of [...relationships]){const r=this.relationships.get(id);if(!nodes.has(r.source)&&!nodes.has(r.target))relationships.delete(id);}
  }
  for(const id of relationships){const r=this.relationships.get(id);if(criteria.types.length){nodes.add(r.source);nodes.add(r.target);}}
  this.matches={nodes,relationships};
  if(this.onlyMatches)this.showMatches();
  return this.matches;
 }
 showMatches(){
  if(!this.matches)return 0;
  const ids=[...this.matches.nodes].slice(0,MAX_SHOWN);
  this.shown=new Set(ids);this.expanded=new Map();
  for(const id of [...this.pinned])if(!this.shown.has(id))this.pinned.delete(id);
  return ids.length;
 }
 isMatch(kind,id){if(!this.matches)return null;return kind==='node'?this.matches.nodes.has(id):this.matches.relationships.has(id);}

 // ---- what the view shows in words ---------------------------------------------------------------------------------
 select(kind,id){
  if(kind==='node'&&this.nodes.has(id))this.selected={kind,id};
  else if(kind==='relationship'&&this.relationships.has(id))this.selected={kind,id};
  else this.selected=null;
  return this.selected;
 }
 /** Find a node by how people name it: its caption, "Label caption", or its id. */
 findNode(name,label){
  const wanted=lower(String(name||'').trim());if(!wanted)return null;
  const pool=[...this.nodes.values()].filter(node=>!label||node.labels.some(item=>lower(item)===lower(label)));
  return pool.find(node=>lower(this.caption(node))===wanted)||pool.find(node=>lower(node.labels[0]+' '+this.caption(node))===wanted)
   ||pool.find(node=>lower(node.id)===wanted)||pool.find(node=>lower(this.caption(node)).includes(wanted))||null;
 }
 relationshipName(r){return this.caption(this.nodes.get(r.source))+' -['+r.type+']-> '+this.caption(this.nodes.get(r.target));}
 counts(){return {nodes:this.nodes.size,relationships:this.relationships.size,shownNodes:this.shown.size,shownRelationships:this.shownRelationships().length};}
 /** Rows for the Table tab: every shown node, then every shown relationship. `text` is each one's properties as
 * words, which the Table's filter looks in too. */
 rows(){
  const rows=[];
  const words=properties=>{const text=Object.entries(properties).map(([key,value])=>key+' '+valueText(value)).join(' ');return text.length>2000?text.slice(0,2000):text;};
  for(const id of this.shown){const node=this.nodes.get(id);rows.push({key:'n:'+id,kind:'node',name:this.caption(node),what:node.labels.join(', '),id,degree:this.degree(id),text:words(node.properties)});}
  for(const r of this.shownRelationships())rows.push({key:'r:'+r.id,kind:'relationship',name:this.relationshipName(r),what:r.type,id:r.id,degree:0,text:words(r.properties)});
  return rows;
 }
 /** The Text tab: a plain text table of the shown rows, as the Neo4j Browser's Text view gives one. */
 textTable({limit=1000,width=48,headers=['Kind','Labels or type','Caption','Properties'],kinds={node:'node',relationship:'relationship'}}={}){
  // Widths count columns, so Chinese, Japanese and Korean text lines up with the rest.
  const cut=text=>{
   const value=String(text).replace(/\s+/g,' ');if(textWidth(value)<=width)return value;
   let out='',used=0;for(const ch of value){const size=WIDE.test(ch)?2:1;if(used+size>width-1)break;out+=ch;used+=size;}
   return out+'…';
  };
  const lines=this.rows().slice(0,limit).map(row=>{
   const item=row.kind==='node'?this.nodes.get(row.id):this.relationships.get(row.id);
   const properties=Object.entries(item.properties).map(([key,value])=>key+': '+valueText(value)).join('; ');
   return [kinds[row.kind],row.what,row.name,properties].map(cut);
  });
  const all=[headers.map(cut),...lines];
  const widths=headers.map((_,column)=>Math.max(...all.map(line=>textWidth(line[column]))));
  const rule=(left,middle,right)=>left+widths.map(size=>'─'.repeat(size+2)).join(middle)+right;
  const line=cells=>'│'+cells.map((cell,column)=>' '+cell+' '.repeat(widths[column]-textWidth(cell))+' ').join('│')+'│';
  return [rule('┌','┬','┐'),line(all[0]),rule('├','┼','┤'),...lines.map(line),rule('└','┴','┘')].join('\n');
 }
 /** What an AI app reads (the describe action): counts, labels and types, the find, the chosen item, the shown nodes. */
 describe({limit=60}={}){
  const chosen=this.selected?this.selected.kind==='node'?(()=>{const node=this.nodes.get(this.selected.id);return {kind:'node',caption:this.caption(node),labels:node.labels,properties:node.properties,
    neighbours:this.neighbours(node.id).size,hiddenNeighbours:this.hiddenNeighbours(node.id),pinned:this.pinned.has(node.id),expanded:this.expanded.has(node.id)};})()
   :(()=>{const r=this.relationships.get(this.selected.id);return {kind:'relationship',type:r.type,from:this.caption(this.nodes.get(r.source)),to:this.caption(this.nodes.get(r.target)),properties:r.properties};})():null;
  return {...this.counts(),directed:this.directed,
   labels:this.labelCounts().map(row=>({...row,...this.labelStyle(row.label)})),types:this.typeCounts().map(row=>({...row,...this.typeStyle(row.type)})),
   find:this.query?{query:this.query,onlyMatches:this.onlyMatches,nodes:this.matches?.nodes.size||0,relationships:this.matches?.relationships.size||0}:null,
   selected:chosen,
   shown:[...this.shown].slice(0,limit).map(id=>{const node=this.nodes.get(id);return {caption:this.caption(node),labels:node.labels};})};
 }
}

// ---- the find syntax ----------------------------------------------------------------------------------------------
/** `:Person`, `:Person name=Alice`, `name~ali`, `age>30`, `[:KNOWS]`, `(n:Person {name: "Alice"})-[:KNOWS]->()`, and
 * plain words, all of which must match. Returns {labels, types, props: [{key, op, value}], words}. */
export function parseFind(text){
 let source=String(text||'');
 source=source.replace(/\bRETURN\b[\s\S]*$/i,'').replace(/\b(MATCH|WHERE|AND)\b/gi,' ');
 source=source.replace(/([(\[])\s*[A-Za-z_]\w*\s*(?=[:){\]])/g,'$1').replace(/\b[A-Za-z_]\w*\.(?=[A-Za-z_])/g,'');
 // Pattern arrows and empty ends, as in (a)-[:KNOWS]->(b) or (a)<--(b), are not tests.
 source=source.replace(/([)\]])\s*<?-+>?/g,'$1 ').replace(/<?-+>?\s*([(\[])/g,' $1').replace(/\(\s*\)/g,' ');
 const criteria={labels:[],types:[],props:[],words:[]};
 const NAME='[^\\s:()\\[\\]{}=~<>!,"\'|]+';
 const value=`("([^"]*)"|'([^']*)'|[^\\s)\\]},]+)`;
 const pattern=new RegExp(`\\[\\s*:?\\s*(${NAME}(?:\\s*\\|\\s*:?\\s*${NAME})*)\\s*\\]|\\{([^}]*)\\}|(${NAME})\\s*(>=|<=|!=|=|~|>|<|:)\\s*${value}|:(${NAME}(?::${NAME})*)|"([^"]*)"|'([^']*)'|(${NAME})`,'g');
 const unquote=(raw,double,single)=>double!==undefined?double:single!==undefined?single:raw;
 let match;
 while((match=pattern.exec(source))){
  const [,types,map,key,op,raw,double,single,labels,quotedDouble,quotedSingle,word]=match;
  if(types!==undefined){for(const type of types.split('|'))criteria.types.push(type.replace(/^\s*:?\s*/,'').trim());continue;}
  if(map!==undefined){
   const entry=/([^\s:,{}]+)\s*:\s*("([^"]*)"|'([^']*)'|[^,}]+)/g;let item;
   while((item=entry.exec(map)))criteria.props.push({key:item[1],op:'=',value:unquote(item[2].trim(),item[3],item[4])});
   continue;
  }
  if(key!==undefined){criteria.props.push({key,op:op===':'?'=':op,value:unquote(raw,double,single)});continue;}
  if(labels!==undefined){criteria.labels.push(...labels.split(':').filter(Boolean));continue;}
  const text=quotedDouble??quotedSingle??word;
  if(text&&!/^-+>?$|^<-+$/.test(text))criteria.words.push(text);
 }
 return criteria;
}
function compare(actual,op,wanted){
 if(Array.isArray(actual))return op==='!='?actual.every(item=>compare(item,op,wanted)):actual.some(item=>compare(item,op,wanted));
 if(actual==null)return op==='!=';
 const a=Number(actual),b=Number(wanted),numbers=typeof actual==='number'&&wanted!==''&&Number.isFinite(b)||(String(actual).trim()!==''&&Number.isFinite(a)&&Number.isFinite(b)&&String(wanted).trim()!=='');
 switch(op){
  case '=':return numbers?a===b:lower(valueText(actual))===lower(wanted);
  case '!=':return numbers?a!==b:lower(valueText(actual))!==lower(wanted);
  case '~':return lower(valueText(actual)).includes(lower(wanted));
  case '>':return numbers&&a>b;case '<':return numbers&&a<b;case '>=':return numbers&&a>=b;case '<=':return numbers&&a<=b;
 }
 return false;
}
function property(properties,key){const found=Object.keys(properties).find(item=>lower(item)===lower(key));return found===undefined?undefined:properties[found];}
function wordsIn(words,texts){const all=lower(texts.join(' '));return words.every(word=>all.includes(lower(word)));}
function nodeMatches(node,criteria,model){
 if(criteria.labels.some(label=>!node.labels.some(item=>lower(item)===lower(label))))return false;
 if(!criteria.types.length||criteria.labels.length)for(const {key,op,value} of criteria.props)if(!compare(property(node.properties,key),op,value))return false;
 if(criteria.words.length&&!wordsIn(criteria.words,[node.id,model.caption(node),...node.labels,...Object.values(node.properties).map(valueText)]))return false;
 return true;
}
function relationshipMatches(r,criteria,model){
 if(criteria.types.length&&!criteria.types.some(type=>lower(type)===lower(r.type)))return false;
 if(!criteria.labels.length)for(const {key,op,value} of criteria.props)if(!compare(property(r.properties,key),op,value))return false;
 if(criteria.words.length&&!criteria.labels.length&&!wordsIn(criteria.words,[r.type,...Object.values(r.properties).map(valueText)]))return false;
 return true;
}
