/** The closed failure categories a panel reports (phemacast/core/composition_resolution.py), as plain sentences. */
import {t,message,currentLocale} from './i18n.js';
import {terminalPresence} from './terminal-presence.js';
const MESSAGES={
 'source-failed':'The data source could not answer. Try ↻ again later.',
 'local-source-unreachable':'Your local data source is not responding. Start it again in Retis MAS Manager, or choose another source for this panel.',
 'source-timeout':'The data source took too long. Try ↻ again.',
 'source-busy':'The data source is busy. Try ↻ again shortly.',
 // The site's own gateway refused the call at one of its limits; the data source was not asked.
 'site-busy':'The site is busy. Try ↻ again shortly.',
 // This Terminal's own limit on what AI apps may spend today refused a paid step an AI app caused (billing.AIPointsLimit).
 'ai-points-limit':'This step would pass the points AI apps may spend today in this Terminal window. Raise the limit in Settings → AI apps, or allow more points when the AI app asks.',
 'source-unavailable':'The data source does not offer this data.',
 'access-denied':'Your account has no access to this data.',
 'authentication-required':'Your Plaza sign-in expired or is being renewed. Press ↻ again in a few seconds; if it repeats, sign in again.',
 'points-insufficient':'Not enough Plaza points for this request.',
 'request-rejected':'The data source rejected this request.',
 'input-rejected':'The data source could not use these inputs. Check the symbols.',
 'request-conflict':'The request changed while loading. Press ↻ to try again.',
 // The Terminal's own answer when a snapshot no longer matches its layout's definition.
 'Snapshot belongs to another Phema revision.':'This snapshot was saved from an older version of this layout. Open it with parameters, then save a new snapshot.'};
/** What a Terminal route answered, as api() reads it. A failure the Terminal did not handle comes as plain text
 * ("Internal Server Error") or with no body: it reads as a sentence, never as the browser's JSON parse error
 * (a Terminal out of open files). */
export async function answerBody(response){
 if(response.ok)return response.json();
 const text=await response.text();
 try{const body=JSON.parse(text);if(body&&typeof body==='object')return body;}catch{}
 return {detail:t("This Terminal couldn't finish this request (error {0}). Try again in a moment.",String(response.status))};
}
/** The message key for a closed failure category, or null for any other reason. */
export function failureMessage(reason){return typeof reason==='string'&&Object.hasOwn(MESSAGES,reason)?MESSAGES[reason]:null;}
/** A panel whose program on this computer is not answering (browser/engine.py NOT_ANSWERING). */
export const NOT_ANSWERING='local-not-answering';
// What the Terminal says then (local_resources.not_answering), each read in the window's language.
const NAMED_PROGRAM='{0} is not answering on this computer. Start it again in Retis MAS Manager.';
const NAMED=/^(.{1,80}) is not answering on this computer\. Start it again in Retis MAS Manager\.$/;
const PROGRAM='The program on this computer that shows this view is not answering. Start it again in Retis MAS Manager.';
// A program another computer shares with this device (local_resources.PAIRED_NOT_ANSWERING).
const PAIRED_PROGRAM='{0} on {1} is not answering. Check that {1} is on and on this network.';
const PAIRED=/^(.{1,80}) on (.{1,80}) is not answering\. Check that \2 is on and on this network\.$/;
const MANAGER='Retis MAS Manager is not answering on this computer. Try again in a few minutes; if it still does not answer, restart the computer.';
// A program this Terminal never saw (local_resources.UNSEEN_NOT_RUNNING): no advice to start it again.
const UNSEEN='The program that shows this view is not running for this Terminal. Check in Retis MAS Manager that it is installed and running, then open the page again from New Data Browser.';
// A kept page this Terminal's Retis MAS Manager says no component offers, offers only for other computers, or whose
// component it says is not installed or not ready (local_resources.PAGE_NOT_OFFERED, PAGE_NOT_HERE,
// COMPONENT_NOT_INSTALLED, COMPONENT_STOPPED, COMPONENT_NOT_READY). The component is named in English there; the window
// shows its name in its own language from the names beside the sentence, and the state in its own words.
const NOT_OFFERED='This version no longer includes this page. Remove it in New Data Browser.';
const NOT_HERE='This page is not available on this computer. Remove it in New Data Browser.';
const NOT_INSTALLED='Install {0} in Retis MAS Manager to show this view.';
const NOT_INSTALLED_TEXT=/^Install (.{1,80}) in Retis MAS Manager to show this view\.$/;
const STOPPED='{0} is stopped in Retis MAS Manager. Start it there, then open this page again.';
const STOPPED_TEXT=/^(.{1,80}) is stopped in Retis MAS Manager\. Start it there, then open this page again\.$/;
const NOT_READY='{0} is not ready in Retis MAS Manager ({1}). Check it there, then open this page again.';
const NOT_READY_TEXT=/^(.{1,80}) is not ready in Retis MAS Manager \(([A-Za-z ]{1,40})\)\. Check it there, then open this page again\.$/;
// Each other state a component may be in, in the words Retis MAS Manager's page uses (local_resources.STATE_WORDS).
const STATE_WORDS={installing:'Installing',waiting:'Waiting',needs_settings:'Needs settings',starting:'Starting',
 needs_data:'Needs data',needs_server:'Needs its server',unhealthy:'Unhealthy',restarting:'Restarting'};
/** A component's state as a message key: its MAS Manager's word for it, "Component stopped" for a stopped one, or "Not
 * running" for one this Terminal has no word for. */
export function componentState(state){return state==='stopped'?'Component stopped':Object.hasOwn(STATE_WORDS,state)?STATE_WORDS[state]:'Not running';}
const LANGUAGES=['en','zh-Hant','zh-Hans','ja','es','fr'];
// A name a sentence can carry as its argument: short, and with no markup or placeholder.
const shown=text=>typeof text==='string'&&text.trim().length>0&&text.trim().length<=80&&!/[<>&{}]/.test(text);
/** A component's name in a language, from its names in each language (its English one, else the one given). */
export function componentName(names,given,locale=currentLocale()){
 const pick=code=>shown(names?.[code])?names[code].trim():'';
 return pick(locale)||pick('en')||given;
}
// A program this Terminal sees ships the current version of the page (local_resources.newer_page): the panel offers it.
const NAMED_NEWER='{0} ships a newer version of this page. The current version loads without approval.';
const NAMED_NEWER_TEXT=/^(.{1,80}) ships a newer version of this page\. The current version loads without approval\.$/;
const NEWER='A program on this computer ships a newer version of this page. The current version loads without approval.';
/** The Terminal's not-answering sentence as a message key and its arguments; any other text reads as the unnamed one.
 * `names`: the names in each language of the component it names, beside the sentence (browser/engine.py); `locale`:
 * the language the name is given in. `component`: the name the sentence gave, when it names a component. */
export function notAnswering(said,names,locale=currentLocale()){
 if(said===PROGRAM||said===MANAGER||said===UNSEEN||said===NOT_OFFERED||said===NOT_HERE||said===NEWER)return {key:said,args:[]};
 const missing=typeof said==='string'&&NOT_INSTALLED_TEXT.exec(said);
 if(missing)return {key:NOT_INSTALLED,args:[componentName(names,missing[1],locale)],component:missing[1]};
 const stopped=typeof said==='string'&&STOPPED_TEXT.exec(said);
 if(stopped)return {key:STOPPED,args:[componentName(names,stopped[1],locale)],component:stopped[1]};
 const waiting=typeof said==='string'&&NOT_READY_TEXT.exec(said);
 if(waiting&&[...Object.values(STATE_WORDS),'Not running'].includes(waiting[2]))
  return {key:NOT_READY,args:[componentName(names,waiting[1],locale),message(waiting[2])],component:waiting[1]};
 const newer=typeof said==='string'&&NAMED_NEWER_TEXT.exec(said);
 if(newer)return {key:NAMED_NEWER,args:[newer[1]]};
 const paired=typeof said==='string'&&PAIRED.exec(said);
 if(paired)return {key:PAIRED_PROGRAM,args:[paired[1],paired[2]]};
 const named=typeof said==='string'&&NAMED.exec(said);
 return named?{key:NAMED_PROGRAM,args:[named[1]]}:{key:PROGRAM,args:[]};
}
/** The sentence as a panel's note says it: its message key and arguments, the component it names as a message of its
 * own, and `bundle`, a Phema UI catalog giving that name in each language (null for none). The note carries the
 * catalog (data-phema-ui), so it names the component in its window's language, as it says the sentence, and again
 * after that language changes (i18n.applyUI). */
export function notAnsweringNote(said,names){
 const value=notAnswering(said,names,'en');
 if(!value.component||!shown(value.component))return {key:value.key,args:value.args,bundle:null};
 const given=value.component.trim(),each={};
 for(const code of LANGUAGES)if(shown(names?.[code]))each[code]=names[code].trim();
 return {key:value.key,args:[message(given),...value.args.slice(1)],bundle:{version:1,defaultLocale:'en',messages:{[given]:each}}};
}
// The site gateway refused at one of its limits before anything ran (public_transport.site_refusal): the window, a
// refused item and a check all say so in the window's language. The limit's name means nothing to people, so the
// sentence gives only the seconds; a tooltip keeps the limit for reports.
const SITE_BUSY_KEY='The site is busy. Try again in {0} s.';
const SITE_BUSY=/^The site is busy \(its ([a-z][a-z-]{0,31}) limit\)\. Try again in (\d{1,4}) s\.$/;
/** The site-busy sentence in the window's language, or null for any other text. */
export function siteBusy(text){const found=typeof text==='string'&&SITE_BUSY.exec(text);return found?t(SITE_BUSY_KEY,found[2]):null;}
/** The seconds the site-busy sentence asks to wait, or null for any other text. */
export function busySeconds(text){const found=typeof text==='string'&&SITE_BUSY.exec(text);return found?Number(found[2]):null;}
/** Tooltip text: the sentence with the code kept for reports, or any other reason as it is. */
export function failureText(reason,text,names){
 if(reason===NOT_ANSWERING){const said=notAnswering(text,names);return t(said.key,...said.args);}
 const busy=siteBusy(reason);if(busy)return busy+' ('+SITE_BUSY.exec(reason)[1]+')';
 const key=failureMessage(reason);return key?t(key)+' ('+reason+')':String(reason||'');
}
/** A failed request as the viewer reads it: the Terminal's own transport failure in the interface language. The failed
 * upstream may be an agent or Plaza itself (a site restarting answers 502), so it says either may be down, and the
 * Plaza status in the bar checks Plaza again; any other answer as it came. */
// Local access refused: the same advice as the page's notice, in the window's language.
export const NOT_APPROVED='This account has not approved this Terminal yet. Open Terminal settings → Plaza account and choose Request access.';
const WRONG_ACCOUNT='Another account requested access for this window. Sign in to Plaza as this window’s account, then request access again.';
const KIT_ACCESS='Open this Terminal from the address that "python3 terminal.py up" printed, or run "python3 terminal.py open".';
// Page values the page doesn't take, each named by the Terminal (browser/nested.py refused_text).
const REFUSED_SETTING=/^This page does not accept the setting “(.{1,120})”, so it was not kept\.$/;
const REFUSED_SETTINGS=/^This page does not accept the settings “(.+)”, so they were not kept\.$/s;
/** The settings refused page values were for, as the Terminal names them, or null for any other answer. */
export function refusedSettings(detail){
 if(typeof detail!=='string')return null;
 const one=REFUSED_SETTING.exec(detail);if(one)return [one[1]];
 const several=REFUSED_SETTINGS.exec(detail);return several?several[1].split('”, “'):null;
}
/** Those settings in the window's language. */
export function refusedText(names){
 return names.length===1?t('This page does not accept the setting “{0}”, so it was not kept.',names[0])
  :t('This page does not accept the settings {0}, so they were not kept.',names.map(name=>t('“{0}”',name)).join(t(', ')));
}
/** The settings a window left out when it opened, because its page no longer takes them. */
export function leftOutText(names){return t('This page no longer accepts the setting “{0}”, so it was left out.',names.join(', '));}
// Plaza's answers about the devices on Plaza (prompits/core/pipeline_access.py), said to the owner in the window's
// language, as the MAS Manager's page says them (attas/mas_manager/ui/manager.js PLAZA_WORDS). Plaza says "1 device"
// since 2026-12-08 and "1 devices" before; the owner's words carry no count noun (Alvin, 2026-12-08, the relay walk's
// finding 1). Plaza's fixed sentences read through the message table below like any other.
const RELAY_WORDS=[[/^(.{1,120}) has no free seat: its owner allows (\d+) devices?\. Its owner can remove a device or raise the limit\.$/,
  'No free seat on {0}: its limit is {1}. Remove a device or raise the limit.'],
 [/^.{1,120}'s owner has used every seat the account allows \((\d+)\)\. Its owner can remove a device or ask for a larger allowance\.$/,
  'Every seat your account allows ({0}) is used. Remove a device from one of your agents first.'],
 [/^Your agents' limits would add up to (\d+) devices?; your account allows (\d+)\.$/,
  'Your agents\' limits would add up to {0}, more than your account allows ({1}).']];
/** Plaza's sentence about the devices on Plaza as the owner reads it, or null for any other answer. */
export function relayRefusal(detail){
 for(const [pattern,key] of RELAY_WORDS){const found=typeof detail==='string'&&pattern.exec(detail);if(found)return t(key,...found.slice(1));}
 return null;
}
export function requestFailure(detail){
  // A Terminal answer with its own plain sentence above (a snapshot that no longer matches its layout) reads as that
  // sentence, in the window's language; the window title and the Browser showed the raw answer.
  const known=failureMessage(detail);if(known)return t(known);
  const settings=refusedSettings(detail);if(settings)return refusedText(settings);
  // The failed upstream may be an agent or Plaza itself; the top bar's Plaza status rechecks Plaza (connected.js).
  if(detail==='Registered upstream is unavailable.')return t('An agent or Plaza can’t be reached now. Press ↻ again in a moment.');
  // A panel the Terminal no longer has, usually because the Terminal restarted under this tab.
  // A panel the Terminal no longer has. Once this tab has seen its Terminal stop or restart, the notice at the top of the
  // tab says what to do next (reload here, or continue in the tab the app opened), so the panel points there rather than
  // saying something else. A panel keeps the text it got when its request failed, so it has to stay true when the notice
  // changes. Otherwise, such as after a long sleep, reloading this tab opens the panel again.
  if(detail==='Browser unavailable in this Terminal window.')return terminalPresence()==='up'
   ?t('This panel is no longer open in this Terminal. Reload this tab.')
   :t('This panel closed when the Terminal restarted. Follow the notice at the top of this tab.');
  const app=typeof detail==='string'&&/^Open this Terminal from the (.{1,60}) icon's menu: choose Open\.$/.exec(detail);
  if(app)return t('To sign in, open this Terminal from the {0} icon\'s menu: choose Open.',app[1]);
  // A program on this computer that shows a view and no longer answers, by its name (local_resources.not_answering).
  const program=typeof detail==='string'&&NAMED.exec(detail);
  if(program)return t('{0} is not answering on this computer. Start it again in Retis MAS Manager.',program[1]);
  const paired=typeof detail==='string'&&PAIRED.exec(detail);
  if(paired)return t(PAIRED_PROGRAM,paired[1],paired[2]);
  if(detail===KIT_ACCESS)return t('To sign in, open this Terminal from the address that "python3 terminal.py up" printed, or run "python3 terminal.py open".');
  // Plaza's answers about the devices on Plaza (Settings, Connections, Devices on Plaza).
  const relay=relayRefusal(detail);if(relay)return relay;
  const busy=siteBusy(detail);if(busy)return busy;
  // Each account approves this Terminal for itself.
  if(detail===NOT_APPROVED||detail===WRONG_ACCOUNT)return t(detail);
  // Any other sentence this Terminal or Plaza says in its own words (an expired sign-in, an account the Plaza owner
  // blocked) reads in the window's language; anything else as it came.
  return typeof detail==='string'?t(detail):detail;
}
