/** Graph files read into one property-graph shape (Alvin, 2026-12-11: "build a Graph View to view and explore graphe
 * data. support multiple data format, neo4j browser style"; plan: docs/plans/graph-view.md).
 *
 * Every format becomes {directed, nodes: [{id, labels, properties, at?}], relationships: [{id, type, source, target,
 * properties}]}: ids are strings, labels and types are short names, properties hold plain values (text, numbers, true or
 * false, lists of them). It is the shape AssetStorage's graph assets keep (prompits/core/asset_store.py graph_put), with
 * an edge's label called its type, as Neo4j calls it. `at` is a position the file gave (GEXF viz, GML graphics), used
 * as the layout's start.
 *
 * Read: Neo4j's JSON (apoc.export.json lines or array; the HTTP API's Cypher results with their graph; the Neo4j
 * Browser's Export JSON and driver records, with nodes, relationships and paths anywhere in a row; the Query API's
 * elementId form), GraphML, GEXF, GML, DOT, CSV/TSV (an edge list, a node file, an edge file, Neo4j's import headers)
 * and d3's nodes-and-links JSON. Nothing is fetched and nothing runs: XML entities are only the five named ones and
 * character references, and a DOCTYPE is skipped, never read.
 *
 * It runs in the Terminal's confined frame (plain modules joined by phemacast/agent_view/plain_modules.py) and in Node
 * for its tests: no DOM, no imports.
 */
export const MAX_ELEMENTS=50000;
export const DEFAULT_LABEL='Node';
export const DEFAULT_TYPE='RELATED';
export const FORMATS=['neo4j-json','cypher-json','graphml','gexf','gml','dot','csv','d3-json'];
export const FORMAT_NAMES={'neo4j-json':'Neo4j JSON','cypher-json':'Cypher result JSON','graphml':'GraphML','gexf':'GEXF',
 'gml':'GML','dot':'DOT','csv':'CSV','d3-json':'d3 JSON'};
const EXTENSIONS={graphml:'graphml',gexf:'gexf',gml:'gml',dot:'dot',gv:'dot',csv:'csv',tsv:'csv'};
const NAME_KEYS=['name','title','caption','label','displayName','username','text'];
const LABEL_KEYS=['labels','type','category','group','class','kind'];

/** A file the Graph View can't read. `code` and `args` let a view say it in its own language; `message` is English. */
export class GraphFormatError extends Error{constructor(message,code='',args=[]){super(message);this.name='GraphFormatError';this.code=code;this.args=args;}}

/** A builder that keeps ids unique, merges a node seen twice and counts toward MAX_ELEMENTS. */
export function graphBuilder({directed=true}={}){
 const nodes=new Map(),relationships=new Map(),aliases=new Map();
 let truncated=false,relationshipCount=0;
 const room=()=>{if(nodes.size+relationships.size>=MAX_ELEMENTS){truncated=true;return false;}return true;};
 const builder={
  directed,
  get truncated(){return truncated;},
  alias(from,to){if(from!=null&&from!=='')aliases.set(String(from),String(to));},
  resolve(id){const key=String(id);return aliases.get(key)??key;},
  has(id){return nodes.has(builder.resolve(id));},
  node(id,labels,properties,at){
   const key=builder.resolve(id);if(!key)return null;
   const found=nodes.get(key);
   if(found){
    // A node first met as a relationship's end (labelled Node) takes the labels its own record gives.
    for(const label of cleanLabels(labels))if(!found.labels.includes(label)&&!(label===DEFAULT_LABEL&&found.labels.length))found.labels.push(label);
    if(found.labels.length>1)found.labels=found.labels.filter(label=>label!==DEFAULT_LABEL);
    Object.assign(found.properties,cleanProperties(properties));
    if(at&&!found.at)found.at=at;
    if(labels!=null||properties!=null)delete found.placeholder;
    return found;
   }
   if(!room())return null;
   const given=cleanLabels(labels);
   const node={id:key,labels:given.length?given:[DEFAULT_LABEL],properties:cleanProperties(properties)};
   if(at&&Number.isFinite(at.x)&&Number.isFinite(at.y))node.at={x:at.x,y:at.y};
   if(labels==null&&properties==null)node.placeholder=true;
   nodes.set(key,node);return node;
  },
  relationship(id,type,source,target,properties){
   const from=builder.resolve(source),to=builder.resolve(target);
   if(!from||!to)return null;
   if(!nodes.has(from)&&!builder.node(from))return null;
   if(!nodes.has(to)&&!builder.node(to))return null;
   let key=id==null||id===''?'r'+(relationshipCount+1):String(id);
   if(relationships.has(key)){const same=relationships.get(key);if(same.source===from&&same.target===to)return same;key=key+'~'+(relationshipCount+1);}
   if(!room())return null;
   relationshipCount+=1;
   const relationship={id:key,type:cleanType(type),source:from,target:to,properties:cleanProperties(properties)};
   relationships.set(key,relationship);return relationship;
  },
  graph(){
   const list=[...nodes.values()].map(node=>{const copy={id:node.id,labels:node.labels,properties:node.properties};if(node.at)copy.at=node.at;return copy;});
   return {directed:builder.directed,nodes:list,relationships:[...relationships.values()]};
  },
 };
 return builder;
}

export function cleanLabels(value){
 const list=Array.isArray(value)?value:typeof value==='string'?value.split(/[:;,|]/):value==null?[]:[value];
 const out=[];
 for(const item of list){const text=String(item??'').trim().slice(0,40);if(text&&!out.includes(text))out.push(text);if(out.length>=8)break;}
 return out;
}
export function cleanType(value){const text=String(value??'').trim().slice(0,40);return text||DEFAULT_TYPE;}
export function cleanValue(value,depth=0){
 if(value==null)return null;
 if(typeof value==='number')return Number.isFinite(value)?value:String(value);
 if(typeof value==='boolean')return value;
 if(typeof value==='string')return value.length>4000?value.slice(0,4000):value;
 if(typeof value==='bigint')return Number(value);
 if(Array.isArray(value))return depth>2?String(value):value.slice(0,200).map(item=>cleanValue(item,depth+1));
 if(typeof value==='object'){
  if(isInteger(value))return integerOf(value);
  if(depth>2)return String(value);
  const out={};let count=0;for(const [key,item] of Object.entries(value)){if(++count>100)break;out[String(key).slice(0,80)]=cleanValue(item,depth+1);}return out;
 }
 return String(value);
}
export function cleanProperties(value){
 if(!value||typeof value!=='object'||Array.isArray(value))return {};
 const out={};let count=0;
 for(const [key,item] of Object.entries(value)){if(++count>200)break;const name=String(key).slice(0,80);if(name)out[name]=cleanValue(item);}
 return out;
}
// The Neo4j driver writes 64-bit integers as {low, high}.
function isInteger(value){return value&&typeof value==='object'&&Object.keys(value).length===2&&Number.isInteger(value.low)&&Number.isInteger(value.high);}
function integerOf(value){return value.high*4294967296+(value.low>>>0);}
const idText=value=>value==null?'':isInteger(value)?String(integerOf(value)):String(value);

/** The format a file is in, from its name and then its content. */
export function detectFormat(text,name=''){
 const extension=String(name).toLowerCase().match(/\.([a-z0-9]+)$/)?.[1]||'';
 if(EXTENSIONS[extension])return EXTENSIONS[extension];
 const head=String(text).replace(/^﻿/,'').trimStart().slice(0,4096);
 if(head.startsWith('<')){
  if(/<graphml[\s>]/i.test(head))return 'graphml';
  if(/<gexf[\s>]/i.test(head))return 'gexf';
  throw new GraphFormatError('This XML file is neither GraphML nor GEXF.','xml');
 }
 if(head.startsWith('{')||head.startsWith('['))return jsonKind(text);
 if(/^(?:strict\s+)?(?:di)?graph\b[^{\[]*\{/i.test(head.replace(/^(?:\s*(?:\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/))*/,'').trimStart()))return 'dot';
 if(/^(?:\s*(?:#[^\n]*|creator\s+"[^"]*"|comment\s+"[^"]*"|version\s+\S+))*\s*graph\s*\[/i.test(head))return 'gml';
 if(/[,\t;]/.test(head.split(/\r?\n/)[0]||''))return 'csv';
 throw new GraphFormatError(unreadable(),'unreadable',[Object.values(FORMAT_NAMES).join(', ')]);
}
export function unreadable(){return 'This file is not a graph the Graph View reads. It reads '+Object.values(FORMAT_NAMES).join(', ')+'.';}

function jsonKind(text){
 const value=parseJSON(text);
 if(value.lines)return 'neo4j-json';
 const data=value.data;
 if(data&&typeof data==='object'&&!Array.isArray(data)){
  if(Array.isArray(data.results)||(data.data&&Array.isArray(data.data.values)))return 'cypher-json';
  if(Array.isArray(data.nodes)&&(Array.isArray(data.links)||Array.isArray(data.edges)||Array.isArray(data.relationships)))return 'd3-json';
  if(data.type==='node'||data.type==='relationship')return 'neo4j-json';
  if(data.graph&&typeof data.graph==='object')return 'cypher-json';
 }
 if(Array.isArray(data)&&data.some(item=>item&&typeof item==='object'&&(item.type==='node'||item.type==='relationship')&&('id' in item)))return 'neo4j-json';
 if(Array.isArray(data))return 'cypher-json';
 throw new GraphFormatError('This JSON file holds no graph: no nodes and links, no Neo4j export and no Cypher result.','jsonNoGraph');
}
// JSON, or JSON lines (apoc.export.json writes one object a line).
function parseJSON(text){
 const source=String(text).replace(/^﻿/,'');
 try{return {data:JSON.parse(source)};}catch(error){
  const lines=source.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
  if(lines.length>1){try{return {data:lines.map(line=>JSON.parse(line)),lines:true};}catch{}}
  {const detail=String(error.message||error).slice(0,120);throw new GraphFormatError('This JSON file could not be read: '+detail,'jsonBroken',[detail]);}
 }
}

/** Read one file: {graph, format, warnings}. */
export function parseGraph(text,{name='',format}={}){
 const kind=format||detectFormat(text,name);
 const warnings=[];
 const read={'neo4j-json':readNeo4jJSON,'cypher-json':readCypherJSON,'d3-json':readD3,graphml:readGraphML,gexf:readGEXF,gml:readGML,dot:readDOT,csv:readCSV}[kind];
 if(!read)throw new GraphFormatError(unreadable(),'unreadable',[Object.values(FORMAT_NAMES).join(', ')]);
 const builder=read(String(text).replace(/^﻿/,''),warnings,name);
 if(builder.truncated)warnings.push(TRUNCATED);
 const graph=builder.graph();
 if(!graph.nodes.length)throw new GraphFormatError('This '+FORMAT_NAMES[kind]+' file has no nodes.','noNodes',[FORMAT_NAMES[kind]]);
 return {graph,format:kind,warnings};
}

/** Several files as one graph (a node file and an edge file, say): nodes merge by id, and files with nodes go first. */
export function parseGraphFiles(files){
 const read=files.map(file=>({file,format:file.format||detectFormat(file.text,file.name)}));
 const builder=graphBuilder({directed:true}),warnings=[],formats=[];
 // CSV node files before edge files, so an edge finds its ends with their labels.
 read.sort((a,b)=>csvRank(a)-csvRank(b));
 for(const {file,format} of read){
  const result=parseGraph(file.text,{name:file.name,format});
  formats.push(format);warnings.push(...result.warnings);
  mergeInto(builder,result.graph);
 }
 return {graph:builder.graph(),format:formats[0],formats,warnings};
}
function csvRank({file,format}){if(format!=='csv')return 0;const head=String(file.text).split(/\r?\n/,1)[0].toLowerCase();return /(^|[,\t;])\s*"?(?::start_id|source|from|start|src)\b/.test(head)?2:1;}
export function mergeInto(builder,graph){
 if(graph.directed===false)builder.directed=false;
 for(const node of graph.nodes)builder.node(node.id,node.labels,node.properties,node.at);
 for(const relationship of graph.relationships)builder.relationship(relationship.id,relationship.type,relationship.source,relationship.target,relationship.properties);
 return builder;
}

// ---- Neo4j JSON: apoc.export.json ------------------------------------------------------------------------------------
function readNeo4jJSON(text,warnings){
 const parsed=parseJSON(text),items=Array.isArray(parsed.data)?parsed.data:[parsed.data],builder=graphBuilder();
 for(const item of items){
  if(!item||typeof item!=='object')continue;
  if(item.type==='node')builder.node(idText(item.id),item.labels,item.properties);
 }
 for(const item of items){
  if(!item||typeof item!=='object'||item.type!=='relationship')continue;
  const start=item.start&&typeof item.start==='object'?item.start:{id:item.start},end=item.end&&typeof item.end==='object'?item.end:{id:item.end};
  for(const ending of [start,end])if(!builder.has(idText(ending.id)))builder.node(idText(ending.id),ending.labels||null,ending.properties||null);
  builder.relationship(idText(item.id),item.label??item.type_name??item.relType,idText(start.id),idText(end.id),item.properties);
 }
 return builder;
}

// ---- Cypher results: the HTTP API, the Query API, the Browser's Export JSON and driver records ------------------------
function readCypherJSON(text,warnings){
 const {data}=parseJSON(text),builder=graphBuilder();
 const pending=[];
 const node=value=>{
  const id=idText(value.elementId??value.identity??value.id);
  if(value.elementId!=null&&value.identity!=null)builder.alias(idText(value.identity),id);
  builder.node(id,value.labels,value.properties);
 };
 const relationship=value=>pending.push(value);
 const walk=(value,depth=0)=>{
  if(!value||typeof value!=='object'||depth>8)return;
  if(Array.isArray(value)){for(const item of value)walk(item,depth+1);return;}
  if(isNodeLike(value)){node(value);return;}
  if(isRelationshipLike(value)){relationship(value);return;}
  if(Array.isArray(value.segments)){walk(value.start,depth+1);walk(value.end,depth+1);for(const segment of value.segments){walk(segment.start,depth+1);walk(segment.end,depth+1);walk(segment.relationship,depth+1);}return;}
  if(value.graph&&typeof value.graph==='object'){
   for(const item of value.graph.nodes||[])node(item);
   for(const item of value.graph.relationships||[])relationship(item);
   return;
  }
  if(Array.isArray(value._fields)){walk(value._fields,depth+1);return;}
  for(const item of Object.values(value))walk(item,depth+1);
 };
 if(data&&typeof data==='object'&&Array.isArray(data.errors)&&data.errors.length&&!(data.results||[]).length)
  {const detail=String(data.errors[0]?.message||'').slice(0,160);throw new GraphFormatError('This Cypher result holds an error, not a graph: '+detail,'cypherError',[detail]);}
 if(data&&Array.isArray(data.results)){
  for(const result of data.results)for(const row of result.data||[]){
   if(row.graph)walk({graph:row.graph});else{walk(row.row);readMeta(row,builder,warnings);}
  }
 }else if(data&&data.data&&Array.isArray(data.data.values))walk(data.data.values);
 else walk(data);
 for(const value of pending){
  const start=idText(value.startNodeElementId??value.start??value.startNode??value.startNodeId);
  const end=idText(value.endNodeElementId??value.end??value.endNode??value.endNodeId);
  const id=idText(value.elementId??value.identity??value.id);
  builder.relationship(id,value.type,start,end,value.properties);
 }
 return builder;
}
function isNodeLike(value){return Array.isArray(value.labels)&&(value.properties===undefined||typeof value.properties==='object')&&(value.elementId!=null||value.identity!=null||value.id!=null);}
function isRelationshipLike(value){return typeof value.type==='string'&&value.type!=='node'&&value.type!=='relationship'
 &&(value.startNodeElementId!=null||value.start!=null||value.startNode!=null||value.startNodeId!=null)
 &&(value.endNodeElementId!=null||value.end!=null||value.endNode!=null||value.endNodeId!=null);}
// Rows without a graph: their meta names nodes, whose row values are the node's properties. Without their ends a
// relationship can't be drawn.
function readMeta(row,builder,warnings){
 const meta=Array.isArray(row.meta)?row.meta:[],values=Array.isArray(row.row)?row.row:[];
 meta.forEach((entry,index)=>{
  if(entry&&entry.type==='node'&&values[index]&&typeof values[index]==='object')builder.node(idText(entry.elementId??entry.id),null,values[index]);
  else if(entry&&entry.type==='relationship'&&!warnings.includes(META_ONLY))warnings.push(META_ONLY);
 });
}
const META_ONLY='Some relationships are left out: ask Neo4j for the "graph" result format to include them.';
const HYPEREDGES='Hyperedges are left out: the Graph View draws relationships between two nodes.';
const TRUNCATED='Only the first '+MAX_ELEMENTS.toLocaleString('en')+' nodes and relationships were read.';
/** The notes a read may give, by code, so a view can say them in its own language. */
export const WARNINGS=Object.freeze({truncated:TRUNCATED,metaOnly:META_ONLY,hyperedges:HYPEREDGES});

// ---- d3: {nodes, links} -------------------------------------------------------------------------------------------
function readD3(text,warnings){
 const {data}=parseJSON(text),builder=graphBuilder({directed:data.directed!==false});
 const nodes=Array.isArray(data.nodes)?data.nodes:[];
 const links=data.links||data.edges||data.relationships||[];
 const byIndex=[];
 nodes.forEach((item,index)=>{
  if(!item||typeof item!=='object'){const id=String(item);byIndex[index]=id;builder.node(id,null,{name:id});return;}
  const id=idText(item.id??item.key??item.name??index);byIndex[index]=id;
  const {labels,properties}=splitLabels(item,['id','key','x','y','vx','vy','fx','fy','index']);
  builder.node(id,labels,properties,Number.isFinite(item.x)&&Number.isFinite(item.y)?{x:item.x,y:item.y}:null);
 });
// d3 links name their ends by id, or by index when the nodes have no id.
 const end=value=>{
  if(value&&typeof value==='object')return idText(value.id??value.key??value.name);
  if(Number.isInteger(value)&&!builder.has(idText(value))&&byIndex[value]!=null)return byIndex[value];
  return idText(value);
 };
 links.forEach((item,index)=>{
  if(!item||typeof item!=='object')return;
  const source=end(item.source??item.from??item.start),target=end(item.target??item.to??item.end);
  const properties={...item};for(const key of ['source','target','from','to','start','end','id','type','label','relationship','index'])delete properties[key];
  builder.relationship(idText(item.id??''),item.type??item.relationship??item.label,source,target,properties);
 });
 return builder;
}
// A record's labels (labels, type, category, group...) apart from its other properties.
function splitLabels(item,drop=[]){
 const properties={};let labels=null;
 for(const [key,value] of Object.entries(item)){
  if(drop.includes(key))continue;
  if(labels==null&&LABEL_KEYS.includes(key)&&value!=null&&value!==''&&(typeof value!=='object'||Array.isArray(value))){
   labels=Array.isArray(value)?value:key==='group'&&typeof value==='number'?['Group '+value]:[value];
   if(key!=='labels')properties[key]=value;
   continue;
  }
  properties[key]=value;
 }
 return {labels,properties};
}

// ---- XML for GraphML and GEXF -------------------------------------------------------------------------------------
const ENTITIES={amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"};
export function xmlText(value){
 return String(value).replace(/&(#x[0-9a-fA-F]+|#[0-9]+|[A-Za-z]+);/g,(whole,name)=>{
  if(name[0]==='#'){const code=name[1]==='x'||name[1]==='X'?parseInt(name.slice(2),16):parseInt(name.slice(1),10);return Number.isFinite(code)&&code>0&&code<=0x10FFFF?String.fromCodePoint(code):whole;}
  return ENTITIES[name]??whole;
 });
}
/** A small XML reader: elements {name, attrs, children, text}. Comments, processing instructions and a DOCTYPE are
 * skipped; CDATA is text. Names keep their prefix (viz:position). */
export function parseXML(text){
 const root={name:'#root',attrs:{},children:[],text:''},stack=[root];
 const tag=/<!--[\s\S]*?-->|<!\[CDATA\[([\s\S]*?)\]\]>|<\?[\s\S]*?\?>|<!DOCTYPE(?:[^\[>]|\[[\s\S]*?\])*>|<\/\s*([^\s>]+)\s*>|<([^\s/>!?]+)((?:\s+[^\s=/>]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>|([^<]+)/g;
 const attribute=/([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
 let match;
 while((match=tag.exec(text))){
  const [whole,cdata,closing,opening,attrs,selfClosing,body]=match;
  const top=stack[stack.length-1];
  if(body!==undefined){if(body.trim())top.text+=xmlText(body);continue;}
  if(cdata!==undefined){top.text+=cdata;continue;}
  if(closing!==undefined){
   if(stack.length>1&&top.name===closing)stack.pop();
   else{const at=stack.map(item=>item.name).lastIndexOf(closing);if(at>0)stack.length=at;}
   continue;
  }
  if(opening!==undefined){
   const element={name:opening,attrs:{},children:[],text:''};
   let item;attribute.lastIndex=0;while((item=attribute.exec(attrs||'')))element.attrs[item[1]]=xmlText(item[2]??item[3]??'');
   top.children.push(element);if(!selfClosing)stack.push(element);
   continue;
  }
  if(whole.startsWith('<')&&!/^<(?:!--|!\[CDATA\[|\?|!DOCTYPE)/.test(whole))throw new GraphFormatError('This XML file is broken near "'+whole.slice(0,40)+'".','brokenNear',['XML','"'+whole.slice(0,40)+'"']);
 }
 return root;
}
const local=name=>String(name).replace(/^.*:/,'');
const childrenNamed=(element,name)=>element.children.filter(child=>local(child.name)===name);
const firstNamed=(element,name)=>element.children.find(child=>local(child.name)===name)||null;
function typed(value,type){
 const text=String(value??'');
 switch(String(type||'').toLowerCase()){
  case 'int':case 'integer':case 'long':case 'short':case 'byte':case 'float':case 'double':case 'number':{const number=Number(text.trim());return text.trim()!==''&&Number.isFinite(number)?number:text;}
  case 'boolean':case 'bool':return /^(true|1|yes)$/i.test(text.trim());
  case 'liststring':case 'listint':case 'listlong':case 'listfloat':case 'listdouble':case 'listboolean':{
   const items=text.replace(/^\[|\]$/g,'').split(/[|,]/).map(item=>item.trim()).filter(Boolean);
   return items.map(item=>typed(item,String(type).slice(4)));
  }
  default:return text;
 }
}

function labelText(element,depth=0){
 if(depth>6)return '';
 for(const child of element.children){
  if(/Label$/.test(local(child.name))&&child.text.trim())return child.text.trim().slice(0,200);
  const inner=labelText(child,depth+1);if(inner)return inner;
 }
 return '';
}
function readGraphML(text,warnings){
 const document=firstNamed(parseXML(text),'graphml');
 if(!document)throw new GraphFormatError('This file has no <graphml> element.','missing',['GraphML','<graphml>']);
 const keys={node:{},edge:{}};
 for(const key of childrenNamed(document,'key')){
  const domains=key.attrs.for==='all'||!key.attrs.for?['node','edge']:[key.attrs.for];
  const name=key.attrs['attr.name']||key.attrs.id,type=key.attrs['attr.type']||'string',fallback=firstNamed(key,'default');
  for(const domain of domains)if(keys[domain])keys[domain][key.attrs.id]={name,type,fallback:fallback?typed(fallback.text,type):undefined};
 }
 const graphs=childrenNamed(document,'graph');
 if(!graphs.length)throw new GraphFormatError('This GraphML file has no <graph>.','missing',['GraphML','<graph>']);
 const builder=graphBuilder({directed:graphs[0].attrs.edgedefault!=='undirected'});
 const data=(element,domain)=>{
  const values={};
  for(const [id,key] of Object.entries(keys[domain]))if(key.fallback!==undefined)values[key.name]=key.fallback;
  for(const item of childrenNamed(element,'data')){
   const key=keys[domain][item.attrs.key];
   if(!key){if(item.text.trim())values[item.attrs.key]=item.text;continue;}
   // yEd and other drawing extensions: only the text of their label, as the caption.
   if(item.children.length&&!item.text.trim()){const text=labelText(item);if(text&&values.label===undefined)values.label=text;continue;}
   values[key.name]=typed(item.text,key.type);
  }
  return values;
 };
 const edges=[];let hyper=false;
 const visit=graph=>{
  for(const element of graph.children){
   const kind=local(element.name);
   if(kind==='node'){
    const values=data(element,'node');
    let labels=element.attrs.labels??values.labels??null;
    if(values.labels!==undefined)delete values.labels;
    if(labels==null&&typeof values.label==='string'&&/^:/.test(values.label)){labels=values.label;delete values.label;}
    builder.node(element.attrs.id,labels!=null?labels:null,values);
    for(const inner of childrenNamed(element,'graph'))visit(inner);
   }else if(kind==='edge')edges.push(element);
   else if(kind==='hyperedge')hyper=true;
   else if(kind==='graph')visit(element);
  }
 };
 for(const graph of graphs)visit(graph);
 for(const element of edges){
  const values=data(element,'edge');
  let type=element.attrs.label??values.label??values.type??values.labels;
  for(const key of ['label','type','labels'])if(values[key]===type)delete values[key];
  builder.relationship(element.attrs.id,typeof type==='string'?type.replace(/^:/,''):type,element.attrs.source,element.attrs.target,values);
 }
 if(hyper)warnings.push(HYPEREDGES);
 return builder;
}

function readGEXF(text,warnings){
 const document=firstNamed(parseXML(text),'gexf');
 const graph=document&&firstNamed(document,'graph');
 if(!graph)throw new GraphFormatError('This GEXF file has no <graph>.','missing',['GEXF','<graph>']);
 const builder=graphBuilder({directed:graph.attrs.defaultedgetype!=='undirected'});
 const attributes={node:{},edge:{}};
 for(const block of childrenNamed(graph,'attributes')){
  const domain=block.attrs.class==='edge'?'edge':'node';
  for(const item of childrenNamed(block,'attribute')){const fallback=firstNamed(item,'default');attributes[domain][item.attrs.id]={name:item.attrs.title||item.attrs.id,type:item.attrs.type,fallback:fallback?typed(fallback.text,item.attrs.type):undefined};}
 }
 const values=(element,domain)=>{
  const out={};
  for(const key of Object.values(attributes[domain]))if(key.fallback!==undefined)out[key.name]=key.fallback;
  const box=firstNamed(element,'attvalues');
  for(const item of box?childrenNamed(box,'attvalue'):[]){const key=attributes[domain][item.attrs.for??item.attrs.id];out[key?key.name:(item.attrs.for??item.attrs.id)]=key?typed(item.attrs.value,key.type):item.attrs.value;}
  return out;
 };
 const nodesBlock=firstNamed(graph,'nodes'),edgesBlock=firstNamed(graph,'edges');
 const readNodes=block=>{for(const element of block?childrenNamed(block,'node'):[]){
  const properties=values(element,'node');
  if(element.attrs.label!=null)properties.label=element.attrs.label;
  const found=splitLabels(properties);
  const position=firstNamed(element,'position');
  const at=position?{x:Number(position.attrs.x),y:Number(position.attrs.y)}:null;
  builder.node(element.attrs.id,found.labels,found.labels?found.properties:properties,at&&Number.isFinite(at.x)&&Number.isFinite(at.y)?at:null);
  const inner=firstNamed(element,'nodes');if(inner)readNodes(inner);
 }};
 readNodes(nodesBlock);
 for(const element of edgesBlock?childrenNamed(edgesBlock,'edge'):[]){
  const properties=values(element,'edge');
  if(element.attrs.weight!=null)properties.weight=Number(element.attrs.weight);
  const type=element.attrs.label??element.attrs.kind??properties.type??properties.label;
  for(const key of ['type','label'])if(properties[key]===type)delete properties[key];
  if(element.attrs.type==='undirected'&&builder.directed&&graph.attrs.defaultedgetype==='undirected')builder.directed=false;
  builder.relationship(element.attrs.id,type,element.attrs.source,element.attrs.target,properties);
 }
 return builder;
}

// ---- GML ----------------------------------------------------------------------------------------------------------
function gmlTokens(text){
 const tokens=[],pattern=/\s+|#[^\n]*|"((?:[^"\\]|\\.)*)"|(\[)|(\])|([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(?![A-Za-z_])|([A-Za-z_][A-Za-z0-9_]*)|(.)/gy;
 let match;
 while(pattern.lastIndex<text.length&&(match=pattern.exec(text))){
  const [,string,open,close,number,word,other]=match;
  if(string!==undefined)tokens.push({kind:'value',value:xmlText(string.replace(/\\(.)/g,'$1'))});
  else if(open)tokens.push({kind:'['});else if(close)tokens.push({kind:']'});
  else if(number!==undefined)tokens.push({kind:'value',value:Number(number)});
  else if(word!==undefined)tokens.push({kind:'word',value:word});
  else if(other!==undefined)throw new GraphFormatError('This GML file is broken near "'+text.slice(match.index,match.index+30)+'".','brokenNear',['GML','"'+text.slice(match.index,match.index+30)+'"']);
 }
 return tokens;
}
function gmlList(tokens,at,depth=0){
 const list=[];
 while(at.i<tokens.length){
  const token=tokens[at.i];
  if(token.kind===']'){if(depth===0)throw new GraphFormatError('This GML file closes a list it never opened.','gmlClose');at.i+=1;return list;}
  if(token.kind!=='word')throw new GraphFormatError('This GML file has a value without a key.','gmlValue');
  at.i+=1;const next=tokens[at.i];
  if(!next)throw new GraphFormatError('This GML file ends after a key.','gmlEndsKey');
  if(next.kind==='['){at.i+=1;list.push([token.value,gmlList(tokens,at,depth+1)]);}
  else if(next.kind==='value'||next.kind==='word'){at.i+=1;list.push([token.value,next.value]);}
  else throw new GraphFormatError('This GML file is broken after "'+token.value+'".','brokenAfter',['GML','"'+token.value+'"']);
 }
 if(depth>0)throw new GraphFormatError('This GML file ends inside a list.','gmlOpen');
 return list;
}
const gmlRecord=list=>{const out={};for(const [key,value] of list){if(Array.isArray(value))continue;if(!(key in out))out[key]=value;}return out;};
function readGML(text,warnings){
 const top=gmlList(gmlTokens(text),{i:0});
 const graph=top.find(([key,value])=>key==='graph'&&Array.isArray(value));
 if(!graph)throw new GraphFormatError('This GML file has no graph [ ... ].','missing',['GML','graph [ ... ]']);
 const body=graph[1],head=gmlRecord(body);
 const builder=graphBuilder({directed:Number(head.directed)===1});
 for(const [key,value] of body){
  if(key!=='node'||!Array.isArray(value))continue;
  const record=gmlRecord(value),id=record.id??record.label;
  const graphics=value.find(([name,item])=>name==='graphics'&&Array.isArray(item));
  const position=graphics?gmlRecord(graphics[1]):null;
  const properties={...record};delete properties.id;
  const found=splitLabels(properties);
  builder.node(idText(id),found.labels,found.labels?found.properties:properties,position&&Number.isFinite(position.x)&&Number.isFinite(position.y)?{x:position.x,y:position.y}:null);
 }
 let index=0;
 for(const [key,value] of body){
  if(key!=='edge'||!Array.isArray(value))continue;
  const record=gmlRecord(value);index+=1;
  const properties={...record};for(const name of ['source','target','id','label','type'])delete properties[name];
  builder.relationship(idText(record.id??''),record.type??record.label,idText(record.source),idText(record.target),properties);
 }
 return builder;
}

// ---- DOT ----------------------------------------------------------------------------------------------------------
function dotTokens(text){
 const tokens=[];let i=0;const n=text.length;
 while(i<n){
  const c=text[i];
  if(/\s/.test(c)){i+=1;continue;}
  if(c==='/'&&text[i+1]==='/'){while(i<n&&text[i]!=='\n')i+=1;continue;}
  if(c==='/'&&text[i+1]==='*'){const end=text.indexOf('*/',i+2);i=end<0?n:end+2;continue;}
  if(c==='#'&&(i===0||text[i-1]==='\n')){while(i<n&&text[i]!=='\n')i+=1;continue;}
  if(c==='-'&&(text[i+1]==='>'||text[i+1]==='-')){tokens.push({kind:'edge',value:text.slice(i,i+2)});i+=2;continue;}
  if('{}[]=;,:'.includes(c)){tokens.push({kind:c});i+=1;continue;}
  if(c==='"'){
   let value='';i+=1;
   while(i<n&&text[i]!=='"'){if(text[i]==='\\'&&i+1<n){const next=text[i+1];value+=next==='"'?'"':next==='\n'?'':'\\'+next;i+=2;continue;}value+=text[i];i+=1;}
   if(i>=n)throw new GraphFormatError('This DOT file has a string that never ends.','dotString');
   i+=1;
   // "a" + "b" joins two strings.
   const last=tokens[tokens.length-1];
   if(last&&last.kind==='+'){tokens.pop();tokens[tokens.length-1].value+=value;}else tokens.push({kind:'id',value,quoted:true});
   continue;
  }
  if(c==='+'&&tokens.length&&tokens[tokens.length-1].quoted){tokens.push({kind:'+'});i+=1;continue;}
  if(c==='<'){
   let depth=0,start=i;
   do{if(text[i]==='<')depth+=1;else if(text[i]==='>')depth-=1;i+=1;}while(i<n&&depth>0);
   if(depth>0)throw new GraphFormatError('This DOT file has an HTML label that never ends.','dotHtml');
   tokens.push({kind:'id',value:text.slice(start+1,i-1),html:true});continue;
  }
  const word=/[A-Za-z_\u0080-￿][A-Za-z0-9_\u0080-￿]*|-?(?:\.\d+|\d+(?:\.\d*)?)/y;word.lastIndex=i;
  const match=word.exec(text);
  if(match){tokens.push({kind:'id',value:match[0]});i+=match[0].length;continue;}
  throw new GraphFormatError('This DOT file is broken near "'+text.slice(i,i+30)+'".','brokenNear',['DOT','"'+text.slice(i,i+30)+'"']);
 }
 return tokens;
}
const DOT_KEYWORDS=new Set(['strict','graph','digraph','node','edge','subgraph']);
function readDOT(text,warnings){
 const tokens=dotTokens(text);let at=0;
 const peek=(offset=0)=>tokens[at+offset];
 const keyword=(token,word)=>token&&token.kind==='id'&&!token.quoted&&token.value.toLowerCase()===word;
 const expect=kind=>{const token=tokens[at];if(!token||token.kind!==kind)throw new GraphFormatError('This DOT file is broken: expected "'+kind+'" near '+describe(token)+'.',token?'dotExpected':'dotExpectedEnd',['"'+kind+'"',token?describe(token):'']);at+=1;return token;};
 const describe=token=>token?'"'+String(token.value??token.kind).slice(0,30)+'"':'the end';
 if(keyword(peek(),'strict'))at+=1;
 const head=tokens[at];
 if(!keyword(head,'graph')&&!keyword(head,'digraph'))throw new GraphFormatError('A DOT file starts with graph or digraph.','dotStart');
 at+=1;
 const builder=graphBuilder({directed:keyword(head,'digraph')});
 if(peek()&&peek().kind==='id')at+=1;
 const attrList=()=>{
  const values={};
  while(peek()&&peek().kind==='['){
   at+=1;
   while(peek()&&peek().kind!==']'){
    const key=expect('id').value;let value=true;
    if(peek()&&peek().kind==='='){at+=1;value=expect('id').value;}
    values[key]=value;
    if(peek()&&(peek().kind===','||peek().kind===';'))at+=1;
   }
   expect(']');
  }
  return values;
 };
 const nodeAttributes=values=>{
  const properties={};let labels=null;
  for(const [key,value] of Object.entries(values)){
   if(labels==null&&['labels','type','class','group','category'].includes(key)){labels=value;continue;}
   properties[key]=numeric(value);
  }
  return {labels,properties};
 };
 const nodeId=()=>{const id=expect('id').value;if(peek()&&peek().kind===':'){at+=1;expect('id');if(peek()&&peek().kind===':'){at+=1;expect('id');}}return id;};
 let edgeCount=0;
 const statements=(defaults)=>{
  // Each block's defaults start from its parent's; returns the ids of the nodes it named.
  const scope={node:{...defaults.node},edge:{...defaults.edge}},named=new Set();
  while(peek()&&peek().kind!=='}'){
   const token=peek();
   if(token.kind===';'){at+=1;continue;}
   if(keyword(token,'node')&&peek(1)&&peek(1).kind==='['){at+=1;Object.assign(scope.node,attrList());continue;}
   if(keyword(token,'edge')&&peek(1)&&peek(1).kind==='['){at+=1;Object.assign(scope.edge,attrList());continue;}
   if(keyword(token,'graph')&&peek(1)&&peek(1).kind==='['){at+=1;attrList();continue;}
   if(token.kind==='id'&&peek(1)&&peek(1).kind==='='){at+=3;continue;}
   // A node, a subgraph, or the first end of an edge chain.
   const ends=[endpoint(scope,named)];
   while(peek()&&peek().kind==='edge'){at+=1;ends.push(endpoint(scope,named));}
   const values=attrList();
   if(ends.length===1){
    if(ends[0].node){const {labels,properties}=nodeAttributes({...scope.node,...values});builder.node(ends[0].ids[0],labels,properties);}
   }else{
    const attributes={...scope.edge,...values},properties={};
    for(const [key,value] of Object.entries(attributes))if(!['label','type'].includes(key))properties[key]=numeric(value);
    for(let index=0;index+1<ends.length;index+=1)
     for(const from of ends[index].ids)for(const to of ends[index+1].ids){edgeCount+=1;builder.relationship(attributes.id??'',attributes.type??attributes.label,from,to,properties);}
   }
   if(peek()&&(peek().kind===';'||peek().kind===','))at+=1;
  }
  return named;
 };
 const endpoint=(scope,named)=>{
  const token=peek();
  if(keyword(token,'subgraph')||(token&&token.kind==='{')){
   if(keyword(token,'subgraph')){at+=1;if(peek()&&peek().kind==='id')at+=1;}
   expect('{');const inner=statements(scope);expect('}');
   for(const id of inner)named.add(id);
   return {ids:[...inner],node:false};
  }
  if(!token||token.kind!=='id'||(!token.quoted&&DOT_KEYWORDS.has(token.value.toLowerCase())))throw new GraphFormatError('This DOT file is broken near '+describe(token)+'.',token?'brokenNear':'endsEarly',['DOT',token?describe(token):'']);
  const id=nodeId();named.add(id);
  if(!builder.has(id)){const {labels,properties}=nodeAttributes(scope.node);builder.node(id,labels,properties);}
  return {ids:[id],node:true};
 };
 expect('{');statements({node:{},edge:{}});expect('}');
 return builder;
}
function numeric(value){if(typeof value!=='string')return value;const text=value.trim();return /^-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)&&text.length<17?Number(text):value;}

// ---- CSV and TSV --------------------------------------------------------------------------------------------------
export function parseCSV(text){
 const first=text.split(/\r?\n/,1)[0]||'';
 const delimiter=[',','\t',';','|'].map(d=>[d,first.split(d).length]).sort((a,b)=>b[1]-a[1])[0][0];
 const rows=[];let row=[],field='',quoted=false,i=0;
 while(i<text.length){
  const c=text[i];
  if(quoted){
   if(c==='"'){if(text[i+1]==='"'){field+='"';i+=2;continue;}quoted=false;i+=1;continue;}
   field+=c;i+=1;continue;
  }
  if(c==='"'&&field===''){quoted=true;i+=1;continue;}
  if(c===delimiter){row.push(field);field='';i+=1;continue;}
  if(c==='\n'||c==='\r'){row.push(field);field='';if(row.some(cell=>cell!==''))rows.push(row);row=[];i+=c==='\r'&&text[i+1]==='\n'?2:1;continue;}
  field+=c;i+=1;
 }
 if(quoted)throw new GraphFormatError('This CSV file has a quoted value that never ends.','csvQuote');
 row.push(field);if(row.some(cell=>cell!==''))rows.push(row);
 return rows;
}
const COLUMN=/^\s*([^:(]*?)\s*(?::\s*([A-Za-z_]+(?:\[\])?))?\s*(?:\(([^)]*)\))?\s*$/;
function csvColumns(header){
 return header.map(raw=>{
  const text=String(raw).trim(),match=text.match(COLUMN)||[];
  const name=(match[1]||'').trim(),kind=(match[2]||'').toLowerCase();
  const lower=name.toLowerCase();
  let role='property';
  if(kind==='id'||(!kind&&['id','node','node_id','nodeid','key'].includes(lower)))role='id';
  else if(kind==='start_id'||(!kind&&['source','from','start','src','start_id','source_id'].includes(lower)))role='source';
  else if(kind==='end_id'||(!kind&&['target','to','end','dst','end_id','target_id'].includes(lower)))role='target';
  else if(kind==='label'||(!kind&&['labels','label_list'].includes(lower)))role='labels';
  else if(kind==='type'||(!kind&&['type','relationship','relation','rel_type','edge_type'].includes(lower)))role='type';
  return {raw:text,name:name||(kind==='id'?'id':kind),kind,role};
 });
}
function csvValue(text,kind){
 const value=String(text);
 if(kind.endsWith('[]'))return value===''?[]:value.split(';').map(item=>csvValue(item,kind.slice(0,-2)));
 switch(kind){
  case 'int':case 'long':case 'short':case 'byte':case 'float':case 'double':{const number=Number(value);return value.trim()!==''&&Number.isFinite(number)?number:value;}
  case 'boolean':return /^(true|1|yes)$/i.test(value.trim());
  case 'string':return value;
  default:if(/^-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim())&&value.trim().length<16)return Number(value);
   if(/^(true|false)$/i.test(value.trim()))return value.trim().toLowerCase()==='true';
   return value;
 }
}
function readCSV(text,warnings,name){
 const rows=parseCSV(text);
 if(!rows.length)throw new GraphFormatError('This CSV file is empty.','csvEmpty');
 let columns=csvColumns(rows[0]),body=rows.slice(1);
 const roles=new Set(columns.map(column=>column.role));
 // A file with no names we know: an edge list without a header (source, target, then a type or a weight).
 if(!roles.has('id')&&!roles.has('source')&&columns.length>=2&&columns.length<=3){
  // The first row is a header when its names are words and never appear as an end in the rows under it.
  const ends=new Set(rows.slice(1).flatMap(row=>[String(row[0]??'').trim(),String(row[1]??'').trim()]));
  const header=rows.length>1&&rows[0].every(cell=>/^[A-Za-z_][\w ]*$/.test(cell.trim()))&&!ends.has(String(rows[0][0]).trim())&&!ends.has(String(rows[0][1]).trim());
  columns=[{name:'source',kind:'',role:'source'},{name:'target',kind:'',role:'target'},...(columns.length===3?[{name:header?String(rows[0][2]).trim():'weight',kind:'',role:'property'}]:[])];
  if(header){columns[0].name=String(rows[0][0]).trim();columns[1].name=String(rows[0][1]).trim();}
  else body=rows;
 }
 const has=role=>columns.some(column=>column.role===role);
 const builder=graphBuilder();
 const index=role=>columns.findIndex(column=>column.role===role);
 if(has('source')&&has('target')){
  const source=index('source'),target=index('target'),type=index('type'),id=index('id');
  body.forEach((row,number)=>{
   const properties={};
   columns.forEach((column,at)=>{if(column.role==='property'&&row[at]!==undefined&&row[at]!=='')properties[column.name]=csvValue(row[at],column.kind);});
   builder.relationship(id>=0?row[id]:'',type>=0?row[type]:'',String(row[source]??'').trim(),String(row[target]??'').trim(),properties);
  });
  return builder;
 }
 if(!has('id'))throw new GraphFormatError('This CSV file names no id column and no source and target columns.','csvNoId');
 const id=index('id'),labelAt=index('labels');
 for(const row of body){
  const key=String(row[id]??'').trim();if(!key)continue;
  const properties={};
  columns.forEach((column,at)=>{if(column.role==='property'&&row[at]!==undefined&&row[at]!=='')properties[column.name]=csvValue(row[at],column.kind);});
  let labels=labelAt>=0?row[labelAt]:null;
  // Neo4j's import names an id space as id:ID(Person); with no label column, that is the label.
  if(labels==null&&columns[id].raw.match(/\(([^)]+)\)/))labels=columns[id].raw.match(/\(([^)]+)\)/)[1];
  builder.node(key,labels,properties);
 }
 return builder;
}

// ---- Bytes the frame hands over (base64 parts) ---------------------------------------------------------------------
const BASE64='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const DECODE=(()=>{const table=new Int16Array(128).fill(-1);for(let i=0;i<64;i+=1)table[BASE64.charCodeAt(i)]=i;return table;})();
/** Base64 to bytes, without atob (the confined VM has none). */
export function base64Bytes(text){
 const clean=String(text).replace(/[^A-Za-z0-9+/]/g,'');
 const out=new Uint8Array(Math.floor(clean.length*3/4));let o=0,buffer=0,bits=0;
 for(let i=0;i<clean.length;i+=1){buffer=(buffer<<6)|DECODE[clean.charCodeAt(i)];bits+=6;if(bits>=8){bits-=8;out[o++]=(buffer>>bits)&255;}}
 return out.subarray(0,o);
}
/** UTF-8 bytes to text, without TextDecoder (the confined VM has none). A broken sequence reads as U+FFFD. */
export function utf8Text(bytes){
 const parts=[];let chunk=[];
 for(let i=0;i<bytes.length;){
  const b=bytes[i];let code=0xFFFD,size=1;
  if(b<0x80)code=b;
  else if(b>=0xC2&&b<0xE0&&(bytes[i+1]&0xC0)===0x80){code=((b&0x1F)<<6)|(bytes[i+1]&0x3F);size=2;}
  else if(b>=0xE0&&b<0xF0&&(bytes[i+1]&0xC0)===0x80&&(bytes[i+2]&0xC0)===0x80){code=((b&0x0F)<<12)|((bytes[i+1]&0x3F)<<6)|(bytes[i+2]&0x3F);size=3;if(code<0x800)code=0xFFFD;}
  else if(b>=0xF0&&b<0xF5&&(bytes[i+1]&0xC0)===0x80&&(bytes[i+2]&0xC0)===0x80&&(bytes[i+3]&0xC0)===0x80){code=((b&0x07)<<18)|((bytes[i+1]&0x3F)<<12)|((bytes[i+2]&0x3F)<<6)|(bytes[i+3]&0x3F);size=4;if(code<0x10000||code>0x10FFFF)code=0xFFFD;}
  if(code>0xFFFF){code-=0x10000;chunk.push(0xD800+(code>>10),0xDC00+(code&0x3FF));}else chunk.push(code);
  i+=size;
  if(chunk.length>=8192){parts.push(String.fromCharCode.apply(null,chunk));chunk=[];}
 }
 if(chunk.length)parts.push(String.fromCharCode.apply(null,chunk));
 return parts.join('');
}
/** The text of a file read in base64 parts, in order. */
export function textOfParts(parts){
 const chunks=parts.map(base64Bytes),size=chunks.reduce((sum,chunk)=>sum+chunk.length,0),bytes=new Uint8Array(size);
 let at=0;for(const chunk of chunks){bytes.set(chunk,at);at+=chunk.length;}
 return utf8Text(bytes);
}
