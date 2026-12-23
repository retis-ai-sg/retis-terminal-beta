/** A Phema's form controls inside an agent view (a page's preview, say), working as the Terminal's do.
 *
 * The documents are the page's own (`phemacast:control.*`, after Windows Forms). A control bound to a page value
 * (`dataBindings`) shows it and sets it when the viewer commits a change (a choice, Enter, leaving the box); its events
 * run the page's declarative actions with phemacast's own runtime (phemacast/web/control-runtime.js), so a preview
 * sets the same values the opened page would. The host keeps the values: `onValues(values)` gets what one gesture
 * sets, and a `refresh` or `runReference` action asks `onRefresh()`. Links, other pages and other panels are left to
 * the opened page. Drawn with the view's own DOM, which a confined view's frame provides. */
import {resolve,eventActions,plan,parseValue,LIMITS} from '../../web/control-runtime.js';

// The state each kind shows and sets (as phemacast/web/control-forms.js VALUE).
export const VALUE={textBox:'text',numericUpDown:'value',comboBox:'selectedValue',listBox:'selectedValues',checkedListBox:'checkedValues',
 checkBox:'checked',radioButton:'checked',dateTimePicker:'value',trackBar:'value'};
const CONTAINERS=new Set(['groupBox','panel']);
const same=(a,b)=>a===b||(a!==null&&a!==undefined&&b!==null&&b!==undefined&&String(a)===String(b));
const node=(tag,className,text)=>{const element=document.createElement(tag);if(className)element.className=className;if(text!==undefined)element.textContent=String(text);return element;};

/** A list control's choices as {value, text} (as control-forms.js itemsOf), with `group`, the heading a dropdown's
 * choice sits under, and `disabled`, a choice shown but not chosen, when an item gives them. */
export function itemsOf(doc,scope){
 const source=doc.items!==undefined?resolve(doc.items,scope):resolve(doc.dataSource,scope);
 let rows=Array.isArray(source)?source:Array.isArray(source?.rows)?source.rows:Array.isArray(source?.items)?source.items:[];
 rows=rows.slice(0,LIMITS.items).map(item=>item&&typeof item==='object'&&!Array.isArray(item)
  ?{value:doc.valueMember?item[doc.valueMember]:item.value??item.id??item.text,text:String((doc.displayMember?item[doc.displayMember]:item.text??item.name??item.value)??''),
    ...(typeof item.group==='string'&&item.group?{group:item.group.slice(0,200)}:{}),...(item.disabled===true?{disabled:true}:{})}
  :{value:item,text:String(item??'')});
 if(doc.sorted===true)rows.sort((a,b)=>a.text.localeCompare(b.text,undefined,{numeric:true}));
 return rows;
}

/** A control's value now: the page value it is bound to, else its own property. */
export function valueOf(doc,scope,property=VALUE[doc.type]){
 const binding=doc.dataBindings?.[property];
 if(binding)return resolve(binding,scope);
 if(doc.type==='radioButton'&&property==='checked'&&doc.dataBindings?.value)return same(resolve(doc.dataBindings.value,scope),doc.value);
 return doc[property];
}

/** What one committed change asks of the host: the page values its binding and its events' actions set, and whether
 * a panel is to be read again. Pure, so a test reads it without a page. */
export function gesture(doc,scope,property,next,events){
 const fired=events.map(([event,extra])=>[event,{name:doc.name??null,kind:doc.type,value:next,...extra}]);
 const result=plan(fired.flatMap(([event,detail])=>eventActions(doc,event,detail,scope)),scope.parameters||{});
 const target=doc.type==='radioButton'&&doc.dataBindings?.value&&property==='checked'?(next?doc.dataBindings.value.$param:null):doc.dataBindings?.[property]?.$param;
 const name=typeof target==='string'?target.slice(1):'';
 const value=doc.type==='radioButton'&&doc.dataBindings?.value&&property==='checked'?doc.value:next;
 if(/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(name)&&JSON.stringify((scope.parameters||{})[name])!==JSON.stringify(value))result.values[name]=value??null;
 return {values:result.values,refresh:result.requests.some(request=>request.kind==='refresh'||request.kind==='runReference')};
}

/** Draw `controls` (a control panel's media.controls) into `body`, bound to page `values`. */
export function renderControls(body,controls,{values={},onValues=()=>{},onRefresh=()=>{},translate=text=>text}={}){
 const scope={parameters:values};
 const commit=(doc,property,next,events)=>{
  const {values:set,refresh}=gesture(doc,scope,property,next,events);
  if(Object.keys(set).length)onValues(set);else if(refresh)onRefresh();
 };
 const draw=(doc,into,depth=0)=>{
  if(!doc||typeof doc!=='object'||depth>LIMITS.depth||doc.visible===false)return;
  const kind=doc.type,line=node('div','data-view-control data-view-control-'+String(kind||''));
  line.setAttribute('data-preview-control','');
  const caption=text=>{if(text!==undefined&&text!==null&&text!=='')line.append(node('span','data-view-control-text',translate(String(resolve(text,scope)??''))));};
  const off=input=>{if(doc.enabled===false)input.disabled=true;return input;};
  if(CONTAINERS.has(kind)){
   const group=node('fieldset','data-view-control-group');if(doc.text)group.append(node('legend',undefined,translate(String(doc.text))));
   for(const child of (doc.controls||[]).slice(0,LIMITS.controls))draw(child,group,depth+1);
   into.append(group);return;
  }
  if(kind==='label'||kind==='linkLabel'||kind==='progressBar'){caption(doc.text);into.append(line);return;}
  if(kind==='button'){const press=off(node('button','data-view-control-button',translate(String(resolve(doc.text,scope)??doc.name??''))));press.type='button';
   press.addEventListener('click',()=>commit(doc,null,undefined,[['click',{}]]));line.append(press);into.append(line);return;}
  if(kind==='comboBox'||kind==='listBox'){
   caption(doc.text);
   const items=itemsOf(doc,scope),input=off(node('select','data-view-control-input'));
   if(kind==='listBox')input.multiple=true;
   const now=valueOf(doc,scope);
   // A dropdown whose choices name their groups is one dropdown in two layers (AGENTS.md, pickers choose the place
   // first): each group's choices under its heading, in the order they come.
   const grouped=kind==='comboBox'&&items.some(item=>item.group);
   let heading=null,headingText=null;
   items.forEach((item,index)=>{const option=node('option',undefined,item.text);option.value=String(index);
    if(item.disabled)option.disabled=true;
    option.selected=kind==='listBox'?Array.isArray(now)&&now.some(v=>same(v,item.value)):same(item.value,now);
    if(!grouped){input.append(option);return;}
    if(!heading||item.group!==headingText){heading=node('optgroup');headingText=item.group;heading.setAttribute('label',translate(String(item.group||'')));input.append(heading);}
    heading.append(option);});
   input.addEventListener('change',()=>{
    if(kind==='comboBox'){const index=Number(input.value),item=items[index];if(!item)return;
     commit(doc,'selectedValue',item.value,[['selectedIndexChanged',{selectedIndex:index}],['selectedValueChanged',{}],['selectionChangeCommitted',{selectedIndex:index}]]);}
    else{const chosen=[...(input.options||[])].filter(option=>option.selected).map(option=>items[Number(option.value)]?.value).filter(v=>v!==undefined);
     commit(doc,'selectedValues',chosen,[['selectedIndexChanged',{selectedValues:chosen}]]);}
   });
   line.append(input);into.append(line);return;
  }
  if(kind==='checkedListBox'){
   caption(doc.text);const items=itemsOf(doc,scope),now=valueOf(doc,scope);
   items.forEach(item=>{const row=node('label','data-view-control-check'),box=off(node('input'));box.type='checkbox';
    box.checked=Array.isArray(now)&&now.some(v=>same(v,item.value));
    box.addEventListener('change',()=>{const before=Array.isArray(valueOf(doc,scope))?valueOf(doc,scope):[];
     const chosen=box.checked?[...before.filter(v=>!same(v,item.value)),item.value]:before.filter(v=>!same(v,item.value));
     commit(doc,'checkedValues',chosen,[['itemCheck',{item:item.value,checked:box.checked}]]);});
    row.append(box,node('span',undefined,item.text));line.append(row);});
   into.append(line);return;
  }
  if(kind==='checkBox'||kind==='radioButton'){
   const row=node('label','data-view-control-check'),box=off(node('input'));box.type=kind==='checkBox'?'checkbox':'radio';
   box.checked=valueOf(doc,scope)===true;
   box.addEventListener('change',()=>commit(doc,'checked',box.checked,[['checkedChanged',{}]]));
   row.append(box,node('span',undefined,translate(String(resolve(doc.text,scope)??''))));line.append(row);into.append(line);return;
  }
  if(VALUE[kind]){
   caption(doc.text&&kind!=='textBox'?doc.text:undefined);
   const input=off(node('input','data-view-control-input')),now=valueOf(doc,scope);
   // A day and time picker draws as control-forms.js does: a clock for format 'time', a day and time for a value that
   // has both, else a day.
   input.type={numericUpDown:'number',trackBar:'range'}[kind]||(kind==='dateTimePicker'?(doc.format==='time'?'time'
    :typeof now==='string'&&now.length>10?'datetime-local':'date'):'text');
   for(const key of ['minimum','maximum','increment'])if(typeof doc[key]==='number')input[{minimum:'min',maximum:'max',increment:'step'}[key]]=String(doc[key]);
   if(doc.placeholderText)input.placeholder=translate(String(doc.placeholderText));
   input.value=now===undefined||now===null?'':String(now);
   input.addEventListener('change',()=>{
    if(kind==='textBox'){commit(doc,'text',input.value,[['textChanged',{}]]);return;}
    if(kind==='dateTimePicker'){commit(doc,'value',input.value||null,[['valueChanged',{}]]);return;}
    const parsed=parseValue(input.value,'number');if(parsed.error){input.setAttribute('aria-invalid','true');return;}
    let next=parsed.value;
    if(next!==null){if(typeof doc.minimum==='number')next=Math.max(doc.minimum,next);if(typeof doc.maximum==='number')next=Math.min(doc.maximum,next);
     if(Number.isInteger(doc.decimalPlaces))next=Number(next.toFixed(doc.decimalPlaces));}
    commit(doc,'value',next,[['valueChanged',{}]]);
   });
   line.append(input);into.append(line);return;
  }
  // A kind this kit does not draw (a tab control, a table inside a form): the opened page shows it.
  line.append(node('span','data-view-control-text',translate('Shown when the page opens')));into.append(line);
 };
 body.replaceChildren();
 for(const doc of (Array.isArray(controls)?controls:[]).slice(0,LIMITS.controls))draw(doc,body);
 return {dispose(){}};
}
