export function filterLedger(rows,{query='',action='',from='',to='',timeZone}={}) {
 const needle=query.trim().toLowerCase();
 return rows.filter(row=>{
  const date=new Date(row.created_at);let localDate='';if(Number.isFinite(+date)){if(timeZone){const parts=new Intl.DateTimeFormat('en-GB',{timeZone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date),get=type=>parts.find(p=>p.type===type).value;localDate=[get('year'),get('month'),get('day')].join('-');}else localDate=[date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-');}
  return (!action||(row.kind||row.action)===action)&&(!from||localDate>=from)&&(!to||localDate<=to)&&(!needle||[row.id,row.request_id,row.reason,row.agent_name,row.agentLabel,row.agent_id,row.escrowId,row.source,row.counterparty,...(row.payees||[]).flatMap(p=>[p.provider_username,p.provider_user_id,p.agent_name])].join(' ').toLowerCase().includes(needle));
 });
}
export function csvCell(value) {
 let text=String(value??'');
 // Spreadsheet text must not be interpreted as a formula on opening the export.
 if(typeof value!=='number'&&/^[\s]*[=+@-]/.test(text))text="'"+text;
 return '"'+text.replaceAll('"','""')+'"';
}
// A time as the page shows it (time-display.js displayDateTime): the date and the 24-hour time in `timeZone`.
function zonedTime(value,timeZone){
 const d=new Date(typeof value==='number'?(Math.abs(value)<1e12?value*1000:value):value??'');
 if(value==null||value===''||Number.isNaN(d.getTime()))return '';
 const parts=new Intl.DateTimeFormat('en-GB',{timeZone:timeZone||undefined,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(d);
 const get=type=>parts.find(p=>p.type===type)?.value||'';
 return `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')}`;
}
const recipients=payees=>[...new Set((payees||[]).map(p=>p.provider_username||p.provider_user_id).filter(Boolean))].join('; ');
const who=row=>[row.agentLabel||row.agent_name,recipients(row.payees)].filter(Boolean).join(' · ');
/** The CSV the points page exports, as the page reads (#843): its times in the display zone `timeZone`, its headers and
 * entry names in the viewer's language (`say`), and one row per execution when the page shows them grouped (`grouped`,
 * the page's executions). The UTC time is kept last; the BOM, CRLF and the formula guard stay. */
export function ledgerCSV(rows,{timeZone,say=text=>text,grouped=null}={}) {
 const header=keys=>keys.map(key=>csvCell(say(key))).join(',');
 if(Array.isArray(grouped)){
  const ids=new Set((rows||[]).map(r=>r.id)),shown=grouped.filter(g=>(g.entries||[]).some(r=>ids.has(r.id)));
  const lines=[header(['Date / time','Time zone','Agent / registered recipient','Recorded status','Net change','Ledger entries','UTC time'])];
  for(const g of shown)lines.push([zonedTime(g.createdAt,timeZone),timeZone||'',who(g)||g.entries?.[0]?.counterparty||'',say(g.status||''),g.net,(g.entries||[]).length,g.createdAt??''].map(csvCell).join(','));
  return '\ufeff'+lines.join('\r\n');
 }
 const lines=[header(['Date / time','Time zone','Entry','Source','Agent / registered recipient','Points change','Previous balance','Balance','Pulse','Reason','Reference','Reservation','Transaction','UTC time'])];
 for(const row of rows||[])lines.push([zonedTime(row.created_at,timeZone),timeZone||'',say(row.label||''),say(row.sourceLabel||row.source||''),who(row)||row.counterparty||'',
  row.delta,row.previous_credit_points,row.credit_points,row.pulse||row.practice_id||'',row.reason,row.request_id,row.escrowId,row.id,row.created_at??''].map(csvCell).join(','));
 return '\ufeff'+lines.join('\r\n');
}
// Plaza holds an execution's points before it runs (a reservation) and returns them when it settles or refunds; what
// the work didn't use (report_escrow_release) and the payment are entries of their own. The holds and returns are among a period's credits and debits and cancel out, except
// for an execution with no settlement in this history: its points are still held (`open`, over `openRuns` executions).
export function reservationTotals(rows=[]) {
 let held=0,returned=0;const runs=new Map();
 for(const row of rows){
  const reserve=row.action==='report_escrow_reserve',settle=['report_escrow_capture','report_escrow_refund','report_escrow_release'].includes(row.action);
  if(!reserve&&!settle)continue;
  const key=row.escrowId||row.request_id||row.id,run=runs.get(key)||{held:0,settled:false};runs.set(key,run);
  if(reserve){held+=Math.max(0,-row.delta);run.held+=Math.max(0,-row.delta);}
  else{returned+=Math.max(0,row.delta);run.settled=true;}
 }
 const open=[...runs.values()].filter(run=>run.held&&!run.settled);
 return {held,returned,open:open.reduce((sum,run)=>sum+run.held,0),openRuns:open.length};
}
