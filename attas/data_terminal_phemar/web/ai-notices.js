// What a notice says when an AI app did something in this window: the title names the action and
// the page, and the detail names each changed field by its label, with its value before and after when both are short
// and safe to show. The words come from the action, the page's own title and its own field labels; nothing here knows
// what a page is for. A key, a password, a sign-in value, an identifier or a structured value is never shown: the
// notice only says that such a field changed.
import {t,currentLocale,LANGUAGES} from './i18n.js';

// One sentence for each action. {0} is the AI app, {1} the page (or the workspace, group or item) it acted on.
export const AI_ACTIONS=Object.freeze({
 open:'{0} opened {1}.',
 openInNewWorkspace:'{0} opened {1} in a new workspace.',
 openFor:'{0} opened {1} for {2}.',
 openAgent:'{0} opened the workspaces of {1}.',
 openGroup:'{0} opened the group {1}.',
 close:'{0} closed {1}.',
 front:'{0} brought {1} to the front.',
 maximize:'{0} maximized {1}.',
 place:'{0} moved or resized {1}.',
 tile:'{0} arranged the open pages side by side.',
 gather:'{0} gathered the open pages on one screen.',
 restore:'{0} showed all pages again after one was maximized.',
 switchWorkspace:'{0} switched to the workspace {1}.',
 copyWorkspace:'{0} added a copy of the workspace {1} from another window.',
 saveWorkspace:'{0} saved the workspace {1}.',
 renameWorkspace:'{0} renamed the workspace {1} to {2}.',
 duplicateWorkspace:'{0} duplicated the workspace {1} as {2}.',
 restoreVersion:'{0} restored an earlier version of this window’s workspaces.',
 renameWindow:'{0} named this Terminal window {1}.',
 clearWindowName:'{0} removed this Terminal window’s name.',
 settings:'{0} changed Terminal settings.',
 field:'{0} changed a field on {1}.',
 fields:'{0} changed {2} fields on {1}.',
 sameFields:'{0} set fields on {1} to the values they already had.',
 cell:'{0} changed a table cell on {1}.',
 row:'{0} chose a table row on {1}.',
 press:'{0} pressed “{2}” on {1}.',
 viewAction:'{0} ran “{2}” on {1}.',
 searchAction:'{0} ran “{1}” from the command bar.',
 source:'{0} chose a data source on {1}.',
 showSources:'{0} showed the data sources on {1}.',
 hideSources:'{0} hid the data sources on {1}.',
 showSnapshot:'{0} showed a saved snapshot on {1}.',
 showLive:'{0} showed live content on {1}.',
 saveSnapshot:'{0} saved a snapshot of {1}.',
 star:'{0} added {1} to Favourites.',
 unstar:'{0} removed {1} from Favourites.',
 saveGroup:'{0} saved the group {1}.',
 renameGroup:'{0} renamed the group {1} to {2}.',
});
const LINES=16,CHARS=60,NAME_CHARS=80;

const oneLine=value=>String(value??'').replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g,' ').replace(/\s+/g,' ').trim();
const clip=(value,most)=>value.length>most?value.slice(0,most-1).trimEnd()+'…':value;
const same=(a,b)=>JSON.stringify(a??null)===JSON.stringify(b??null);

// Names (a field's key or label, in any of the interface's languages) of what is never shown. The first line holds what
// an AI app may never set (control-forms.js SECRET); the rest are other words for the same things.
const SECRET=new RegExp(['password|secret|token|api.?key|credential|cookie|authorization',
 'pass.?(?:phrase|code|wd)|access.?key|private.?key|secret.?key|signature|bearer|session.?id|user.?name|e-?mail',
 '(?<![a-z])(?:pin|otp|ssn|cvv|iban|sign.?in|log.?in)(?![a-z])|(?:account|card|passport|identity).?(?:no|num|number|id)(?![a-z])',
 '密碼|密码|金鑰|密鑰|密钥|權杖|令牌|憑證|凭证|驗證碼|验证码|帳號|账号|電子郵件|电子邮件|パスワード|トークン|暗証|contraseña|clave|mot de passe|jeton|courriel|correo'].join('|'),'i');
const UUID=/[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}/i;
/** Whether a field so named holds something that is never shown. */
export const secretName=(...names)=>names.some(name=>typeof name==='string'&&SECRET.test(name));

// A text no person reads: an identifier, a key or its beginning, an address with a sign-in in it, or raw JSON.
function unreadable(text){
 if(UUID.test(text)||/^[[{]/.test(text)||/:\/\/|@/.test(text))return true;
 return text.split(/[\s,;，、；]+/).some(word=>/^(?:sk|pk|ghp|gho|xox[a-z]|AKIA|eyJ)[-_A-Za-z0-9]{6,}/.test(word)
  ||/[A-Za-z0-9_+/=-]{20,}/.test(word)&&/\d/.test(word)&&/[A-Za-z]/.test(word));
}
/** A value as a notice shows it, or null when it is not shown: too long, structured, or not for reading. */
export function shownValue(value){
 if(value===undefined||value===null||value===''||(Array.isArray(value)&&!value.length))return t('(empty)');
 if(typeof value==='boolean')return t(value?'Yes':'No');
 if(typeof value==='number')return Number.isFinite(value)?String(value):null;
 if(typeof value==='string'){const text=oneLine(value);return !text?t('(empty)'):text.length>CHARS||unreadable(text)?null:text;}
 if(!Array.isArray(value)||value.some(item=>!['string','number'].includes(typeof item)))return null;
 const parts=value.map(shownValue);if(parts.includes(null))return null;
 const text=parts.join(', ');return text.length>CHARS?null:text;
}

/** A field's name as a person reads it: its own label in the page's words, else its key written as words. `say` puts the
 * page's words in the interface's language. */
export function fieldLabel(label,key='',say=t){
 const own=oneLine(label).replace(/\s*[:：]$/,'');
 if(own&&!unreadable(own))return clip(say(own),NAME_CHARS);
 const words=oneLine(String(key??'').replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_.-]+/g,' '));
 if(!words||!/^\p{L}/u.test(words)||words.length>CHARS||unreadable(String(key)))return t('A field');
 return say(words[0].toUpperCase()+words.slice(1));
}

// "Label: value" with the colon each language writes.
const COLON={'zh-Hant':'：','zh-Hans':'：',ja:'：',fr:' : '};
const labelled=(label,value)=>label+(COLON[currentLocale()]||': ')+value;
/** One line of the detail: "Stock: 2330.TW → 2303.TW"; only the new value when the earlier one isn't known (`before` left
 * out); and only that it changed when either isn't for showing. */
export function changeLine({label,before,after,hidden=false}){
 const now=hidden?null:shownValue(after),was=hidden||before===undefined?undefined:shownValue(before);
 if(now===null||was===null)return labelled(label,t('changed (value not shown)'));
 return labelled(label,was===undefined?now:was+' → '+now);
}

// A declared choice reads by its title, as the page's own form shows it.
function choiceText(spec,value,say){
 const found=[...(Array.isArray(spec?.oneOf)?spec.oneOf:[]),...(Array.isArray(spec?.anyOf)?spec.anyOf:[])].find(item=>item&&Object.hasOwn(item,'const')&&same(item.const,value));
 return typeof found?.title==='string'?say(found.title):value;
}
/** The lines for the page values that differ between `before` and `after`. `params` holds what the page declares of each
 * (title, default). With `titled`, only fields the page gives a title are named: the rest is what a view keeps for
 * itself. With `opening`, the page has only just opened, so its fields had no earlier value. */
export function changedFields(before,after,{params={},say=t,titled=false,opening=false}={}){
 const was=before||{},now=after||{},lines=[];
 for(const key of new Set([...Object.keys(was),...Object.keys(now)])){
  const spec=params?.[key]&&typeof params[key]==='object'?params[key]:{},read=values=>Object.hasOwn(values,key)&&values[key]!==null?values[key]:spec.default;
  const from=read(was),to=read(now);
  if(same(from,to)||(titled&&typeof spec.title!=='string'))continue;
  lines.push(changeLine({label:fieldLabel(spec.title,key,say),before:opening||from===undefined?undefined:choiceText(spec,from,say),after:choiceText(spec,to,say),
   hidden:secretName(key,spec.title)||spec.writeOnly===true||spec.format==='password'}));
 }
 return lines;
}

const drawnControl=(host,item)=>[...(host?.querySelectorAll?.('[data-control]')||[])].find(node=>node.dataset?.control===item?.control);
/** A control's own label: its text (a check box, a button), else the label drawn just before it, else its name. Read
 * before the control is used, as using it may draw the page again. */
export function controlLabel(host,item,{say=t}={}){
 if(['checkBox','radioButton','button','linkLabel'].includes(item?.kind)&&item.text)return fieldLabel(item.text,item.control,say);
 const drawn=drawnControl(host,item)?.previousElementSibling;
 return fieldLabel(drawn?.dataset?.kind==='label'?drawn.textContent:'',item?.control,say);
}
/** A control as `list()` gives it, with a tab control's tabs as its items, so a tab reads by its name. */
export function controlItem(host,item){
 if(item?.kind!=='tabControl')return item;
 return {...item,items:[...(drawnControl(host,item)?.querySelectorAll?.('[data-tab]')||[])].map(tab=>({value:Number(tab.dataset.tab),text:oneLine(tab.textContent)}))};
}
/** A control's value as its choices read: the text of the item it names, or the value itself. */
export function controlValue(item,value,say=t){
 if(Array.isArray(value))return value.map(one=>controlValue(item,one,say));
 const found=(item?.items||[]).find(choice=>same(choice.value,value)||String(choice.value)===String(value))||(item?.items||[]).find(choice=>choice.text===value);
 return found?say(String(found.text)):value;
}

// Terminal settings an AI app may change (mcp_access.py SETTING_KEYS), by the names Terminal settings gives them, and
// how each one's value reads there. One without a reading is structured, so only its name is said.
const plain=value=>shownValue(value)===null?value:value?t(String(value)[0].toUpperCase()+String(value).slice(1)):value;
const SETTINGS={uiLanguage:['UI language',value=>LANGUAGES[value]||value],theme:['Theme',plain],
 displayTimezone:['Time zone',value=>/^[a-z]+$/.test(String(value))?plain(value):value],specifiedTimezone:['Specified time zone',value=>value],
 displayFormat:['Display format'],marketAppearance:['Market colors & value updates'],sessionName:['Terminal window name',value=>value],
 phemaWindows:['Where pages open'],workspaceHistory:['Workspace history']};
/** The lines for the settings in `values` that the save changed. */
export function changedSettings(before,after,values){
 const lines=[];
 for(const key of Object.keys(values||{})){
  if(same(before?.[key],after?.[key]))continue;
  const [name,read]=SETTINGS[key]||[];
  lines.push(changeLine({label:name?t(name):fieldLabel('',key),hidden:!read||secretName(SETTINGS[key]?'':key),
   before:before?.[key]===undefined?undefined:read?.(before[key]),after:read?.(after?.[key])}));
 }
 return lines;
}

/** The line for a chosen data source, by the sources' names. `before` and `after` are the page's source choices by panel
 * (the Phema's defaults under ':phema'); `operation`, `panel` and `schema` are what the AI app chose. */
export function changedSource(before,after,{operation='source',panel=null,schema=null,chosen=null},say=t){
 const place=operation==='source-default'?':phema':panel;
 const row=choices=>{const menu=place?choices?.[place]:null;return schema?(menu?.schemas||[]).find(item=>item?.id===schema):menu;};
 const now=row(after),was=row(before),sources=[...(now?.sources||[]),...(was?.sources||[]),...Object.values(after||{}).flatMap(menu=>menu?.sources||[])];
 const named=id=>{if(!id)return t('Automatic');const found=sources.find(item=>item?.id===id);return found?.name||found?.agentName||id;};
 return changeLine({label:schema?fieldLabel(now?.label||was?.label,'Data source',say):t('Data source'),
  before:was?named(was.chosen):undefined,after:named(now?now.chosen:chosen)});
}

/** A page's name in a notice: its title in the interface's language and the symbol it shows, as the window list has it. */
export function pageName(title,symbol='',say=t){
 const own=oneLine(title),name=own&&!UUID.test(own)?clip(say(own),NAME_CHARS):t('Page'),shown=symbol?shownValue(symbol):null;
 return shown?t('{0} · {1}',name,shown):name;
}

/** The notice for one action: `{title, body}`. `names` fill the sentence after the AI app's own name; `lines` are the
 * detail, one change a line, and what doesn't fit is counted. */
export function aiNotice(by,action,names=[],lines=[]){
 if(!Object.hasOwn(AI_ACTIONS,action))throw new Error('No words for that action.');
 const said=lines.filter(Boolean),shown=said.length>LINES?[...said.slice(0,LINES),t('And {0} more',said.length-LINES)]:said;
 return {title:t(AI_ACTIONS[action],by,...names.map(name=>typeof name==='number'?name:UUID.test(oneLine(name))?t('Page'):clip(oneLine(name),NAME_CHARS))),body:shown.join('\n')};
}
/** The notice for changed page fields: how many, or that nothing was different. */
export function fieldsNotice(by,page,lines){
 return lines.length===1?aiNotice(by,'field',[page],lines):lines.length?aiNotice(by,'fields',[page,lines.length],lines):aiNotice(by,'sameFields',[page]);
}
