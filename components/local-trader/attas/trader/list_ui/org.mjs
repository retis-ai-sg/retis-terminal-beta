/** Trader View's Org tab: the organizations a Trader belongs to, read from each Portfolio book through the viewer's
 * Terminal (list_view_org.py): membership, the Trader's and the organization's budget, its links, the limits
 * its Risk Controller applies and the rules its Compliance checks its orders against. It only shows them. Alvin, 2026-12-03: "any organization change should be done in org
 * trading view, not any other phema", so every change is made in the Organization Trading View. */
import {fieldsMarkup,escapeHTML,waitingLine} from '../../../phemacast/agent_view/kit/list-detail.mjs';
import {renderControls} from '../../../phemacast/agent_view/kit/controls.mjs';
import {translated,fill} from './words.mjs';

/** The Organization Trading View, by the key the catalog lists it under. */
export const ORG_PAGE='library:organization-trading-view';
/** Where the chosen organization is changed; when this Trader has no capital there, where to set it comes first. */
export const elsewhereText=(pick,words)=>pick.member&&pick.member.active&&!pick.member.budget.amount?words.orgCapital:words.orgElsewhere;

export const pathText=org=>org.path.join(' › ');
export const choiceOf=(book,org)=>book+'|'+org;

/** Every organization the viewer can see, as one picker: grouped under each Portfolio book when there are several
 * (AGENTS.md, pickers choose the place first), the ones the Trader belongs to marked. */
export function orgItems(value,words){
 const books=Array.isArray(value?.books)?value.books:[];
 return books.flatMap(book=>book.organizations.map(org=>{
  const member=book.memberships.find(item=>item.organization===org.id);
  return {value:choiceOf(book.book,org.id),text:pathText(org)+(member?(member.active?' ✓':' · '+words.orgInactive):''),
   ...(books.length>1?{group:book.name}:{})};
 }));
}

/** The chosen organization, its book and the Trader's record there; the first one it belongs to by default. */
export function chosen(value,choice){
 const books=Array.isArray(value?.books)?value.books:[];
 const all=books.flatMap(book=>book.organizations.map(org=>({book,org,member:book.memberships.find(item=>item.organization===org.id)||null})));
 return all.find(item=>choiceOf(item.book.book,item.org.id)===choice)||all.find(item=>item.member&&item.member.active)||all[0]||null;
}

export function budgetText(budget,words){
 if(!budget||budget.mode==='none')return words.orgNoBudget;
 if(budget.mode==='inherit')return fill(words.orgShares,budget.pool||'');
 return budget.from?fill(words.orgAllocatedFrom,budget.from):words.orgTotal;
}
const money=(amount,currency)=>amount?(amount+' '+(currency||'')).trim():'';

/** The chosen organization as the kit's field groups: label over value, never an agent's identity. */
export function orgGroups(pick,words,locale){
 const {org,member}=pick,budget=org.budget||{mode:'none'};
 const groups=[{label:words.orgOrganization,fields:[{label:words.orgPath,value:pathText(org)},
   {label:words.orgYourRole,value:words.roles[org.role]||org.role}]},
  {label:words.orgBudget,fields:[{label:words.orgBudgetKind,value:budgetText(budget,words)},
   ...(budget.amount?[{label:words.orgAmount,value:money(budget.amount,budget.currency)},
    {label:words.orgAllocated,value:money(budget.allocated,budget.currency)},{label:words.orgFree,value:money(budget.free,budget.currency)}]:[])]}];
 if(!member){groups.push({label:words.orgThisTrader,fields:[{label:'',value:words.orgNotMember,wide:true}]});return groups;}
 groups.push({label:words.orgThisTrader,fields:[{label:words.orgMembership,value:member.active?words.orgActive:words.orgInactive},
  {label:words.orgTraderBudget,value:money(member.budget.amount,member.budget.currency)||words.notSet},
  ...(member.missing.length?[{label:words.orgMissing,value:member.missing.map(item=>translated(item,locale)).join(', ')}]:[])]});
 groups.push({label:words.connections,fields:member.links.map(link=>({label:translated(link.role,locale),
  value:(link.state==='missing'?words.notSet:link.name||words.notReachable)+(link.own?' · '+words.orgOwnLink:'')}))});
 return groups;
}

/** Draw the tab for one Trader in `node`; `host` carries the view's send, state, words and redraw. Returns the
 * cleanup for its waiting lines. The only control is the organization picker, which chooses what is shown. */
export function drawOrg(node,row,host){
 const {state,words,locale}=host,id=host.idOf(row),kept=state.orgs.get(id),waits=[];
 const box=document.createElement('div');box.className='tl-org';node.append(box);
 if(!kept||kept.loading){
  if(!kept)loadOrg(row,host);
  waits.push(waitingLine(box,words.orgLoading,locale));return ()=>waits.forEach(line=>line.stop());
 }
 if(kept.error){
  const p=document.createElement('p');p.className='tl-error';p.textContent=kept.error;box.append(p);
  host.button(box,'org_retry',words.refresh,()=>{state.orgs.delete(id);host.redraw();});return ()=>{};
 }
 const value=kept.value,items=orgItems(value,words);
 if(!items.length){
  const p=document.createElement('p');p.className='tl-muted';p.textContent=value.books.length?words.orgNoneVisible:words.orgNoBook;box.append(p);
  return ()=>{};
 }
 const pick=chosen(value,state.orgChoice.get(id)),choice=choiceOf(pick.book.book,pick.org.id);
 const top=document.createElement('div');top.className='tl-org-pick';box.append(top);
 renderControls(top,[{type:'comboBox',name:'organization',text:words.orgOrganization,dropDownStyle:'dropDownList',
   items,dataBindings:{selectedValue:{$param:'/organization'}}}],
  {values:{organization:choice},onValues:values=>{if(typeof values.organization==='string'&&values.organization!==choice){state.orgChoice.set(id,values.organization);host.redraw();}}});
 if(value.unanswered){const p=document.createElement('p');p.className='tl-muted';p.textContent=fill(words.orgUnanswered,value.unanswered);box.append(p);}
 const fields=document.createElement('div');fields.innerHTML=fieldsMarkup(orgGroups(pick,words,locale),{locale});box.append(fields);
 drawLimits(box,row,pick,host,kept,waits);
 drawRules(box,row,pick,host,kept,waits);
 // Where the tab offered changes before: they are made in the Organization Trading View now, a missing capital too.
 const elsewhere=document.createElement('div');elsewhere.className='tl-alerts tl-org-elsewhere';box.append(elsewhere);
 const note=document.createElement('span');note.className='tl-muted';note.textContent=elsewhereText(pick,words);elsewhere.append(note);
 host.button(elsewhere,'open_organization_view',words.openOrg,async()=>{
  try{await host.openPage(ORG_PAGE,words.openOrgHere);}catch(error){note.textContent=String(error?.message||error);}
 });
 return ()=>waits.forEach(line=>line.stop());
}

export async function loadOrg(row,host){
 const id=host.idOf(row),kept={loading:true};host.state.orgs.set(id,kept);
 try{
  kept.value=await host.send('traders_org',{trader:row.agentId,...(row.local?{local:row.local}:{})},240000);
  kept.value.books=Array.isArray(kept.value.books)?kept.value.books:[];
 }catch(error){kept.error=error?.message||String(error);}
 finally{kept.loading=false;if(host.state.orgs.get(id)===kept)host.redraw();}
 return kept;
}

/** What describe tells an AI app about the Org tab's chosen Trader. */
export function describedOrg(row,host){
 const kept=host.state.orgs.get(host.idOf(row));
 if(!kept||kept.loading)return {loading:true};
 if(kept.error)return {error:kept.error};
 return {changes:host.words.orgElsewhere,organizations:kept.value.books.flatMap(book=>book.organizations.map(org=>{
  const member=book.memberships.find(item=>item.organization===org.id);
  return {organization:pathText(org),your_role:org.role,budget:budgetText(org.budget,host.words),
   ...(org.budget.amount?{amount:money(org.budget.amount,org.budget.currency),free:money(org.budget.free,org.budget.currency)}:{}),
   ...(member?{member:member.active,trader_budget:money(member.budget.amount,member.budget.currency),missing:member.missing,
    ...(member.active&&!member.budget.amount?{set_capital:host.words.orgCapital}:{})}:{member:false})};
 }))};
}

// --- limits by asset type, from the organization's Risk Controller ------------------------------------------------------
/** Which Risk Controller and scope the chosen organization's limits are read from: the Trader's record when it is a
 * member (its own limits, then its organization's and those above), else the organization alone. */
export function limitScope(pick){
 const controller=(pick.member&&pick.member.controller)||pick.org.controller;
 if(!controller)return null;
 return {controller,organization_id:pick.org.id,...(pick.member&&pick.member.active?{record:pick.member.record}:{})};
}
const scopeKey=scope=>[scope.controller,scope.organization_id,scope.record||''].join('|');

export function limitText(limit,words){
 const parts=[money(limit.maximum,limit.currency)];
 parts.push(limit.own?(limit.scope==='trader'?words.limitTraders:words.limitThisOrg):fill(words.limitFrom,limit.from||limit.where));
 if(limit.binding)parts.push(words.limitBinding);
 return parts.join(' · ');
}
export const assetText=(type,words)=>type==='*'?words.limitAllTypes:type;

function drawLimits(box,row,pick,host,kept,waits){
 const {words,locale}=host,scope=limitScope(pick);
 const holder=document.createElement('div');holder.className='tl-group';box.append(holder);
 const h=document.createElement('h4');h.className='tl-group-title';h.textContent=words.limitTitle;holder.append(h);
 if(!scope){const p=document.createElement('p');p.className='tl-muted';p.textContent=words.limitNoController;holder.append(p);return;}
 kept.limits=kept.limits||new Map();
 const key=scopeKey(scope),entry=kept.limits.get(key);
 if(!entry||entry.loading){
  if(!entry)loadLimits(row,host,kept,scope);
  waits.push(waitingLine(holder,words.limitLoading,locale));return;
 }
 if(entry.error){const p=document.createElement('p');p.className='tl-error';p.textContent=entry.error;holder.append(p);
  host.button(holder,'limits_retry',words.refresh,()=>{kept.limits.delete(key);host.redraw();});return;}
 const value=entry.value,fields=document.createElement('div');holder.append(fields);
 const shown=value.limits.map(limit=>({label:assetText(limit.assetType,words),value:limitText(limit,words)}));
 if(value.reserved.length)shown.push({label:words.limitReserved,value:value.reserved.map(item=>money(item.amount,item.currency)).join(', ')});
 fields.innerHTML=shown.length?fieldsMarkup([{label:'',fields:shown}],{locale}):`<p class="tl-muted">${escapeHTML(words.limitNone)}</p>`;
}

async function loadLimits(row,host,kept,scope){
 const entry={loading:true};kept.limits.set(scopeKey(scope),entry);
 try{entry.value=await host.send('traders_org_limits',scope,120000);}
 catch(error){entry.error=error?.message||String(error);}
 finally{entry.loading=false;host.redraw();}
}

// --- the rules its Compliance checks its orders against (Alvin, 2026-12-04: "trader can ask compliance for rules") -----
/** Which Compliance and scope the rules are read from: the Trader's active record's Compliance, for this Trader. */
export function ruleScope(row,pick){
 if(!pick.member||!pick.member.active||!pick.member.compliance||!row.agentId)return null;
 // A Local Trader by its own key: its orders carry it as their sender, and its Compliance knows it by it (release 0.3 T1).
 return {compliance:pick.member.compliance,organization_id:pick.org.id,trader:row.local||row.agentId};
}
const ruleKey=scope=>[scope.compliance,scope.organization_id,scope.trader].join('|');

export function ruleFields(rules,words){
 return rules.map(rule=>({label:rule.name,
  value:[rule.text,rule.effect==='warn'?words.ruleWarns:words.ruleBlocks,...(rule.enabled?[]:[words.ruleOff])].join(' · ')}));
}

function drawRules(box,row,pick,host,kept,waits){
 const {words,locale}=host,scope=ruleScope(row,pick);
 const holder=document.createElement('div');holder.className='tl-group';box.append(holder);
 const h=document.createElement('h4');h.className='tl-group-title';h.textContent=words.ruleTitle;holder.append(h);
 const note=line=>{const p=document.createElement('p');p.className='tl-muted';p.textContent=line;holder.append(p);};
 if(!pick.member||!pick.member.active){note(words.ruleNotMember);return;}
 if(!scope){note(words.ruleNoCompliance);return;}
 kept.rules=kept.rules||new Map();
 const key=ruleKey(scope),entry=kept.rules.get(key);
 if(!entry||entry.loading){
  if(!entry)loadRules(host,kept,scope);
  waits.push(waitingLine(holder,words.ruleLoading,locale));return;
 }
 if(entry.error){const p=document.createElement('p');p.className='tl-error';p.textContent=entry.error;holder.append(p);
  host.button(holder,'rules_retry',words.refresh,()=>{kept.rules.delete(key);host.redraw();});return;}
 const value=entry.value;
 if(!value.member)note(words.ruleNotChecked);
 else if(!value.initialized)note(words.ruleUnsaved);
 const groups=[];
 if(value.organization.length)groups.push({label:words.ruleOrganization,fields:ruleFields(value.organization,words)});
 if(value.trader.length)groups.push({label:words.ruleThisTrader,fields:ruleFields(value.trader,words)});
 if(!groups.length){if(value.member&&value.initialized)note(words.ruleNone);return;}
 const fields=document.createElement('div');fields.innerHTML=fieldsMarkup(groups,{locale});holder.append(fields);
}

async function loadRules(host,kept,scope){
 const entry={loading:true};kept.rules.set(ruleKey(scope),entry);
 try{entry.value=await host.send('traders_org_rules',scope,120000);}
 catch(error){entry.error=error?.message||String(error);}
 finally{entry.loading=false;host.redraw();}
}
