/**
 * A view's own controls at the start of a chart's toolbar ("phemacast:chart/1"), before the kit's buttons. The kit knows
 * nothing about what they mean: a group is a row of choices with the current one pressed (one dropdown on a narrow
 * chart, or always with `dropdown`), a button calls back with its key, and the view draws the chart again with whatever
 * it changed.
 *
 *   bar: {groups: [{key, label, choices: [{key, label, title?, disabled?}], current, onChoose(key), dropdown?}],
 *         buttons: [{key, label, title, name?, pressed?, onClick(key)}]}
 *
 * Where the toolbar has room, a dropdown shows its label before it and a button its name beside its symbol (`name`, else
 * its title up to a colon), so nobody has to hover to find Indicators or Indicator sets. A callback that throws leaves the
 * chart as it is.
 */
import {html,set} from './chart-dom.mjs';
import {DRAWING_TOOLS} from './chart-drawings.mjs';

export const MOST_GROUPS=6,MOST_CHOICES=24,MOST_BUTTONS=8,NAME_CHARS=16;
const key=value=>typeof value==='string'||typeof value==='number'&&Number.isFinite(value)?String(value).slice(0,64):'';
const text=(value,most=40)=>typeof value==='string'||typeof value==='number'?String(value).slice(0,most):'';
const call=(fn,chosen)=>{if(typeof fn!=='function')return true;try{fn(chosen);return true;}catch{return false;}};
/** A button's short name: its own, else its title up to a colon ("Events: ex-dividend, EPS" → "Events"), at most
 * NAME_CHARS characters; none when that is its symbol. */
const shortName=(name,title,label)=>{
  const said=(text(name,NAME_CHARS)||text(title,120).split(/[:：]/)[0]).trim(),chars=Array.from(said);
  return chars.length&&chars.length<=NAME_CHARS&&said!==label?said:'';
};

/** The chart kit's own words in Traditional Chinese, for any Chinese locale, where the view's `messages` give none:
 * its tools, its menus and the crosshair's open, high, low and close (chart.mjs). */
export const KIT_WORDS=Object.freeze({'zh-Hant':Object.freeze({'No data':'沒有資料','Reset view':'重設檢視','Log scale':'對數刻度','Select':'選取',
  'Trend line':'趨勢線','Ray':'射線','Horizontal line':'水平線','Vertical line':'垂直線','Parallel channel':'平行通道','Rectangle':'矩形',
  'Fibonacci retracement':'費波納契回檔','Measure':'測量','Text':'文字','Delete drawing':'刪除畫線','Drawing colour':'畫線顏色','Line style':'線條樣式',
  'Line width':'線條粗細','Magnet':'磁吸','Undo':'復原','Redo':'重做','Bar replay':'K線回放','Play':'播放','Pause':'暫停','Next bar':'下一根K線',
  'Replay speed':'回放速度','Stop replay':'結束回放','Drawing tools':'畫線工具','More':'更多','bars':'根K線','O':'開','H':'高','L':'低','C':'收'})});
/** The kit's own words for a locale, or null where it has none (the English it is written in). */
export const kitWords=locale=>/^zh/i.test(String(locale||''))?KIT_WORDS['zh-Hant']:null;

/** The groups and buttons of `bar` that can be drawn: keyed, labelled, bounded. */
export function cleanBar(bar){
  const groups=[],buttons=[];
  for(const group of Array.isArray(bar?.groups)?bar.groups:[]){
    if(groups.length>=MOST_GROUPS)break;
    const choices=(Array.isArray(group?.choices)?group.choices:[]).filter(c=>c&&key(c.key)).slice(0,MOST_CHOICES)
      .map(c=>({key:key(c.key),label:text(c.label)||key(c.key),title:text(c.title,120),disabled:c.disabled===true}));
    if(choices.length)groups.push({key:key(group.key),label:text(group?.label,80),choices,current:key(group.current),onChoose:group.onChoose,dropdown:group.dropdown===true});
  }
  for(const button of Array.isArray(bar?.buttons)?bar.buttons:[]){
    if(buttons.length>=MOST_BUTTONS)break;
    if(button&&key(button.key)&&text(button.label))buttons.push({key:key(button.key),label:text(button.label),title:text(button.title,120),
      name:shortName(button.name,button.title,text(button.label)),pressed:typeof button.pressed==='boolean'?button.pressed:null,onClick:button.onClick});
  }
  return {groups,buttons};
}

/** The kit's drawing tools and styles, as chart.mjs draws them after the view's bar: [key, symbol, title]. */
export const TOOLS=[['select','↖','Select'],['trend','╱','Trend line'],['ray','↗','Ray'],['hline','─','Horizontal line'],['vline','│','Vertical line'],
  ['channel','▱','Parallel channel'],['rect','▭','Rectangle'],['fib','Fib','Fibonacci retracement'],['measure','⇕','Measure'],['text','T','Text']];
export const STYLES=[['color','◐','Drawing colour'],['line','┄','Line style'],['width','≡','Line width']];
// The kit's own button keys, which a view's pick may not take.
const KIT_KEYS=new Set([...TOOLS.map(t=>t[0]),...STYLES.map(t=>t[0]),'delete','magnet','undo','redo','reset','play','next','speed','stop','replay','log','draw']);
/** A view's buttons for the chosen drawing (`picks`): {key, label, title, types, onClick(drawing)}, each shown at the end of
 * the drawing tools only while a drawing of one of its `types` is chosen, at most four. They stay in the row when the
 * tools fold into ✎, room kept for them, so a line chosen on the chart shows its pick without opening a menu. */
export function cleanPicks(list){
  const kept=[];
  for(const item of Array.isArray(list)?list:[]){
    if(kept.length>=4)break;
    const key=typeof item?.key==='string'?item.key:'',types=(Array.isArray(item?.types)?item.types:[]).filter(t=>DRAWING_TOOLS.includes(t));
    if(!/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(key)||KIT_KEYS.has(key)||kept.some(p=>p.key===key)||!types.length||typeof item.onClick!=='function')continue;
    const label=typeof item.label==='string'&&item.label?Array.from(item.label).slice(0,4).join(''):'';if(!label)continue;
    kept.push({key,label,title:typeof item.title==='string'?item.title.slice(0,120):'',types,onClick:item.onClick});
  }
  return kept;
}

/** About how wide a text draws at 12 px, where the toolbar cannot be measured (a hidden chart): Chinese, Japanese and
 * Korean characters about a square, symbols and pictographs a little more, Latin letters about half of one. */
const WIDE=/[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff60\uffe0-\uffe6]/,SYMBOL=/[\u2190-\u2bff]/;
export function textWidth(value){let width=0;for(const c of String(value??''))width+=c.codePointAt(0)>0xffff?16:WIDE.test(c)?12.5:SYMBOL.test(c)?13:7;return width;}
/** The estimates, each with the 2 px gap after it: a symbol button (a host's stylesheet may pad buttons more than the
 * kit's), one with its name, a dropdown as wide as its longest choice (at most 140 px, chart.css), a label, a row. */
export const TOOL_WIDTH=30;
const toolWidth=label=>Math.max(TOOL_WIDTH,textWidth(label)+18);
const estimates=(bar,{narrow,nav,draw,note})=>({
  groups:(bar?.groups||[]).map(group=>narrow||group.dropdown
    ?{label:group.label?textWidth(group.label)+6:0,select:Math.min(146,40+Math.max(...group.choices.map(c=>textWidth(c.label))))}
    :{label:0,select:6+group.choices.reduce((s,c)=>s+10+textWidth(c.label),0)}),
  buttons:(bar?.buttons||[]).map(b=>{const plain=toolWidth(b.label);return {plain,named:b.name?plain+textWidth(b.name)+4:plain};}),
  nav:nav.map(([,label])=>toolWidth(label)),draw:draw.reduce((s,[,label,,,stays])=>stays?s:s+toolWidth(label),0),
  picks:draw.reduce((s,[,label,,,stays])=>stays?s+toolWidth(label):s,0),
  note:note?Math.ceil(textWidth(note)*10/12)+6:0,fold:TOOL_WIDTH});
/** About how wide a cleaned bar draws, in pixels, at its plainest (no labels, no names). */
export function barWidth(bar,{narrow}={}){const z=estimates(bar,{narrow,nav:[],draw:[]});
  return z.groups.reduce((s,g)=>s+g.select,0)+z.buttons.reduce((s,b)=>s+b.plain,0);}

/**
 * The ways a toolbar can be drawn, roomiest first, each one row (Alvin, 2026-12-03: "all tools in one row"):
 * everything in the row with the dropdowns' labels and the buttons' names; then the drawing tools fold into the menu;
 * the labels go; the names go from the last button (Indicators, the first, keeps its name longest); the log button, the
 * replay buttons, the bar's buttons from the last and ⟲ fold; last the bar's groups from the last, so even the narrowest
 * chart keeps every control within reach. A narrow chart starts with its drawing tools folded. Each is {tools, labels,
 * names, log, replay, buttons, reset, groups}: `names` how many of the bar's first buttons show their name, `buttons`
 * and `groups` how many of the bar's last fold.
 */
export function foldSteps({bar,narrow=false,draw=0,reset=false,replay=0,log=false}){
  const count=bar?.buttons?.length||0,groups=bar?.groups?.length||0,steps=[];
  const labelled=(bar?.groups||[]).some(g=>g.label&&(narrow||g.dropdown)),named=(bar?.buttons||[]).map(b=>!!b.name);
  let s={tools:false,labels:labelled,names:named.lastIndexOf(true)+1,log:false,replay:false,buttons:0,reset:false,groups:0};
  const next=change=>{s={...s,...change};steps.push(s);};
  if(!draw||!narrow)steps.push(s);
  if(draw)next({tools:true});else if(!steps.length)steps.push(s);
  if(labelled)next({labels:false});
  while(s.names>0)next({names:s.names>1?named.lastIndexOf(true,s.names-2)+1:0});
  if(log)next({log:true});
  if(replay)next({replay:true});
  for(let n=1;n<=count;n++)next({buttons:n});
  if(reset)next({reset:true});
  for(let n=1;n<=groups;n++)next({groups:n});
  return steps;
}
/** How wide a toolbar draws one way (a step), from the widths of its parts (estimated, or measured: `sizes`). */
export function stepWidth(step,z){
  const groups=z.groups.length,count=z.buttons.length;let width=0;
  z.groups.forEach((g,i)=>{if(i<groups-step.groups)width+=(step.labels?g.label:0)+g.select;});
  z.buttons.forEach((b,i)=>{if(i<count-step.buttons)width+=i<step.names?b.named:b.plain;});
  (z.parts||[]).forEach((part,i)=>{if(!step[part])width+=z.nav[i];});
  if(!step.tools)width+=z.draw+z.note;
  if(menuOf(step))width+=z.fold;
  width+=z.picks||0;  // the picks stay in the row
  return width;
}
const menuOf=step=>step.tools||step.log||step.replay||step.buttons>0||step.reset||step.groups>0;
const moreOf=step=>step.log||step.replay||step.buttons>0||step.reset||step.groups>0;

/**
 * Which way a chart's toolbar is drawn so it keeps one row `width` pixels wide (`room` when measured): the first of
 * foldSteps that fits, else the last. `draw` is how many drawing buttons there are, `reset` whether there is ⟲, `replay`
 * how many replay buttons, `log` whether there is a log button; `nav` and `sizes` (the parts' widths) when known.
 */
export function foldPlan({width,room,bar,narrow=false,draw=0,reset=false,replay=0,log=false,nav=null,drawn=null,note=null,sizes=null}){
  const kit=nav||[...(reset?[['reset','⟲','','reset']]:[]),...Array.from({length:replay},()=>['replay','⏮','','replay']),...(log?[['log','log','','log']]:[])];
  const z=sizes||{...estimates(bar,{narrow,nav:kit,draw:drawn||Array.from({length:draw},()=>['','↖']),note}),parts:kit.map(b=>b[3])};
  const steps=foldSteps({bar,narrow,draw,reset,replay,log}),space=Number.isFinite(room)?room:(Number(width)||0)-16;
  return steps.find(step=>stepWidth(step,z)<=space)||steps[steps.length-1];
}

/** A toolbar button: its symbol, or in the toolbar's menu (`labelled`) its symbol and what it does, or in the row with
 * its name beside its symbol (`name`). */
export function toolButton(parent,label,title,labelled=false,name=''){
  const element=html('button','pc-chart-tool'+(labelled?' pc-chart-menu-item':name?' pc-chart-named':''),parent,labelled||name?null:label);set(element,'type','button');
  if(labelled){html('span','pc-chart-menu-icon',element,label);html('span','pc-chart-menu-label',element,title||label);}
  else if(name){html('span','pc-chart-tool-icon',element,label);html('span','pc-chart-tool-name',element,name);}
  if(title){set(element,'title',title);set(element,'aria-label',title);}
  return element;
}

/** Draws a cleaned bar into the toolbar `parent`; `listen(target, type, fn)` registers what the chart removes on
 * dispose. The last `fold` buttons and the last `foldGroups` groups go into `menu` (the toolbar's menu), a button with
 * its title beside its symbol, a group as a labelled dropdown; choosing one there calls `close` first, so the menu has
 * shut before the view draws anything again. `labels` shows each dropdown's label before it; the first
 * `names` buttons show their name beside their symbol. Returns {selects, buttons, parts}: the dropdowns, whose arrow keys are the
 * dropdown's, not the chart's, every button's element, in order, and what each group and button drew in the row. */
export function barControls(parent,{groups,buttons},{narrow,listen,menu=null,fold=0,foldGroups=0,labels=false,names=0,close=()=>{}}){
  const selects=[],parts={groups:[],buttons:[]};
  groups.forEach((group,index)=>{
    const name=group.label||group.key,folded=!!menu&&index>=groups.length-foldGroups;
    if(narrow||group.dropdown||folded){
      const field=folded?html('div','pc-chart-menu-item pc-chart-menu-field',menu):null;
      const label=folded?html('span','pc-chart-menu-label',field,name):labels&&group.label?html('span','pc-chart-select-label',parent,group.label):null;
      if(label&&!folded)set(label,'aria-hidden','true');
      const select=html('select','pc-chart-select',field||parent);set(select,'aria-label',name);if(name)set(select,'title',name);
      group.choices.forEach((choice,i)=>{
        const option=html('option',null,select,choice.label);option.value=String(i);
        if(choice.title)set(option,'title',choice.title);if(choice.disabled)option.disabled=true;
        if(choice.key===group.current)option.selected=true;
      });
      listen(select,'change',()=>{const choice=group.choices[Number(select.value)];if(folded)close();if(choice&&!choice.disabled)call(group.onChoose,choice.key);});
      selects.push(select);parts.groups.push(folded?null:{label,select});return;
    }
    const row=html('div','pc-chart-group',parent);set(row,'role','group');set(row,'aria-label',name);
    const made=group.choices.map(choice=>{
      const element=html('button','pc-chart-tool',row,choice.label);set(element,'type','button');
      if(choice.title)set(element,'title',choice.title);if(choice.disabled)element.disabled=true;
      return element;
    });
    const press=current=>group.choices.forEach((choice,i)=>set(made[i],'aria-pressed',choice.key===current?'true':'false'));
    press(group.current);
    group.choices.forEach((choice,i)=>listen(made[i],'click',()=>{if(!choice.disabled&&call(group.onChoose,choice.key))press(choice.key);}));
    parts.groups.push({label:null,select:row});
  });
  const made=buttons.map((button,i)=>{
    const folded=!!menu&&i>=buttons.length-fold,element=toolButton(folded?menu:parent,button.label,button.title,folded,!folded&&i<names?button.name:'');
    let pressed=button.pressed;
    if(pressed!==null)set(element,'aria-pressed',String(pressed));
    listen(element,'click',()=>{if(folded)close();if(call(button.onClick,button.key)&&pressed!==null){pressed=!pressed;set(element,'aria-pressed',String(pressed));}});
    parts.buttons.push(folded?null:element);
    return element;
  });
  return {selects,buttons:made,parts};
}

/** An element's box on screen, or null where it has none (a hidden chart, or a host without layout). */
const box=element=>{try{const r=element?.getBoundingClientRect?.();
  return r&&Number.isFinite(r.left)&&Number.isFinite(r.width)?{left:r.left,right:r.left+r.width,width:r.width}:null;}catch{return null;}};
const number=value=>{const n=Number(value);return Number.isFinite(n)?n:0;};
/**
 * The frame's edges on screen, or null where it has no width. Its left is where its root is and its right that plus the
 * width inside it: a page's <html> sits at 0, but the confined runtime's documentElement is the view's root, which the
 * page's padding moves off the frame's edge (8 px on a backtest's chart). Read as starting at 0, a chart drawn again on
 * the page ran past that edge by the padding and folded every tool behind ⋯.
 */
/** Whether `target` (an event's) is `node` or inside it. */
const within=(node,target)=>{if(!node||!target)return false;if(node===target)return true;try{return !!node.contains?.(target);}catch{return false;}};
const frameEdges=()=>{const root=globalThis.document?.documentElement,width=number(root?.clientWidth);if(!(width>0))return null;
  const left=number(box(root)?.left);return {left,right:left+width};};

/**
 * A chart's toolbar in `top`, one row: the view's bar (barControls), the kit's `nav` buttons ([key, label, title, part],
 * part being reset, replay or log), then its `draw` buttons ([key, label, title, closes, stays]), those that `stays`
 * always in the row (a view's picks). What would not fit goes into
 * a menu over the chart in `container`: the drawing tools as their symbols, anything else with what it does beside its
 * symbol, and `note`. Its button is ✎ (Drawing tools) while only those are in it, else ⋯ (More): nobody looks for
 * Compare, Events and Sets behind ✎. Any choice in the menu closes it, and so does a press anywhere on the chart outside
 * it and its button: the plot is clear again. A drawing button in the row marked
 * `closes` closes it too. onClick(key) does what a kit button does.
 *
 * It is first drawn at its roomiest; fit(), once the chart is on the page, measures each part and the room the row has
 * (never past the frame's edges) and draws it again the first way that fits (foldPlan), then checks the row once more.
 * Where nothing can be measured it goes by estimates of `width`. `drop(target)` removes what `listen` registered on an
 * element it takes away. Returns {buttons (key → element), selects, menu, note, plan, open (whether the menu shows),
 * show(on), fit()}.
 */
export function drawToolbar(top,container,{width,bar,narrow,listen,drop=()=>{},say=t=>t,nav=[],draw=[],note=null,open=false,onClick}){
  const has=part=>nav.filter(b=>b[3]===part).length,counts={bar,narrow,draw:draw.length,reset:has('reset')>0,replay:has('replay'),log:has('log')>0};
  const steps=foldSteps(counts);
  let shown=open===true,made=null;
  const show=on=>{shown=!!on;if(!made?.menu)return;made.menu.hidden=!shown;set(made.fold,'aria-expanded',String(shown));};
  const build=plan=>{
    if(made){for(const target of made.listened)drop(target);made.row.remove?.();made.menu?.remove?.();}
    const listened=new Set(),on=(target,type,fn)=>{listened.add(target);listen(target,type,fn);};
    const row=html('div','pc-chart-tools',top),buttons=new Map(),menu=menuOf(plan)?html('div','pc-chart-menu',container):null;
    const [symbol,name]=moreOf(plan)?['⋯','More']:['✎','Drawing tools'],parts={nav:[],draw:[],picks:[],note:null};
    let fold=null;
    if(menu){set(menu,'role','group');set(menu,'aria-label',say(name));}
    const close=()=>{if(shown)show(false);};
    const bars=barControls(row,bar,{narrow,listen:on,menu,fold:plan.buttons,foldGroups:plan.groups,labels:plan.labels,names:plan.names,close});
    const add=(key,label,title,inMenu,labelled,closes)=>{
      const element=toolButton(inMenu?menu:row,label,say(title),labelled);buttons.set(key,element);
      on(element,'click',()=>{if(closes)close();onClick(key);});return element;};
    for(const [key,label,title,part] of nav){const inMenu=!!menu&&plan[part];const element=add(key,label,title,inMenu,inMenu,inMenu);parts.nav.push(inMenu?null:element);}
    if(menu){fold=toolButton(row,symbol,say(name));set(fold,'aria-haspopup','true');buttons.set('draw',fold);on(fold,'click',()=>show(!shown));}
    for(const [key,label,title,closes,stays] of draw){const folded=plan.tools&&stays!==true,element=add(key,label,title,folded,false,folded||closes===true);
      if(stays===true)parts.picks.push(element);else if(!plan.tools)parts.draw.push(element);}
    const small=note?html('small','pc-chart-note',menu||row,note):null;if(small&&!menu)parts.note=small;
    made={plan,row,menu,fold,buttons,selects:bars.selects,note:small,listened,parts:{...parts,bar:bars.parts}};
    show(shown);
  };
  // The roomiest way, to measure; a narrow chart starts with its drawing tools folded.
  build(steps[0]);
  // A press on the chart outside the menu and its button closes it. Registered once, on the chart, so a build that takes
  // the row and menu away keeps it; the chart removes it on dispose.
  listen(container,'pointerdown',event=>{if(!shown||!made?.menu||within(made.menu,event?.target)||within(made.fold,event?.target))return;show(false);});
  const estimated=()=>foldPlan({width,...counts,nav,drawn:draw,note});
  /** The room the row has: the toolbar's line less the title, within the frame's own edges. */
  const room=()=>{
    const line=box(top);if(!line||line.width<=0||!(number(made.row.offsetWidth)>0))return null;  // laid out on a page
    const frame=frameEdges(),left=Math.max(line.left,frame?frame.left:0),right=frame?Math.min(line.right,frame.right):line.right;
    const title=[...(top.children||[])].find(child=>child!==made.row),said=title?Math.min(number(title.scrollWidth)||number(box(title)?.width),(right-left)*.4)+6:0;
    return right-left-said-2;
  };
  /** Each part's width, the gap after it included, as the roomiest way drew them; null where any has no box. */
  const measure=()=>{
    const {parts}=made,order=[];
    parts.bar.groups.forEach((g,i)=>{if(g?.label)order.push(['label',i,g.label]);if(g)order.push(['select',i,g.select]);});
    parts.bar.buttons.forEach((b,i)=>{if(b)order.push(['button',i,b]);});
    parts.nav.forEach((b,i)=>{if(b)order.push(['nav',i,b]);});if(made.fold)order.push(['fold',0,made.fold]);
    parts.draw.forEach(b=>order.push(['draw',0,b]));parts.picks.forEach(b=>order.push(['pick',0,b]));if(parts.note)order.push(['note',0,parts.note]);
    if(!order.length)return null;
    const boxes=order.map(([,,element])=>box(element));
    if(boxes.some((b,i)=>!b||b.width<=0||i&&b.left<=boxes[i-1].left))return null;
    const advance=i=>i<boxes.length-1?boxes[i+1].left-boxes[i].left:boxes[i].width+2;
    const z={groups:bar.groups.map(()=>({label:0,select:0})),buttons:bar.buttons.map(()=>({plain:0,named:0})),nav:nav.map(()=>0),draw:0,picks:0,note:0,fold:0,parts:nav.map(b=>b[3])};
    order.forEach(([kind,i,element],k)=>{
      const width=advance(k);
      if(kind==='label')z.groups[i].label=width;else if(kind==='select')z.groups[i].select=width;
      else if(kind==='nav')z.nav[i]=width;else if(kind==='note')z.note=width;else if(kind==='fold')z.fold=width;
      else if(kind==='draw'){z.draw+=width;if(!z.fold)z.fold=width;}else if(kind==='pick')z.picks+=width;
      else{const icon=box(element.children?.[0]),said=box(element.children?.[1]);
        z.buttons[i]={named:width,plain:bar.buttons[i].name&&icon&&said?Math.max(width-(said.right-icon.right),0):width};}
    });
    if(!z.fold)z.fold=z.nav.find(Boolean)||TOOL_WIDTH;
    return z;
  };
  const overflows=()=>{
    const row=box(made.row),frame=frameEdges();
    return number(made.row.scrollWidth)>number(made.row.clientWidth)+1||!!row&&(row.left<(frame?frame.left:0)-.5||!!frame&&row.right>frame.right+.5);
  };
  const fit=()=>{
    const space=room(),sizes=space===null?null:measure();
    if(!sizes){const plan=estimated();if(JSON.stringify(plan)!==JSON.stringify(made.plan))build(plan);return api;}
    let at=steps.findIndex(step=>stepWidth(step,sizes)<=space);if(at<0)at=steps.length-1;
    if(steps[at]!==made.plan)build(steps[at]);
    // Sub-pixel widths, or a font that came late: the next way, until the row fits (a few at most).
    for(let tries=0;tries<4&&at<steps.length-1&&overflows();tries++)build(steps[++at]);
    return api;
  };
  const api={get buttons(){return made.buttons;},get selects(){return made.selects;},get menu(){return made.menu;},get note(){return made.note;},
    get plan(){return made.plan;},get open(){return shown;},show,fit};
  return api;
}
