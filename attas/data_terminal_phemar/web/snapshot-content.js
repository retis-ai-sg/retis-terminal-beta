/** What a saved Browser snapshot holds, as tables people read: when it was saved, its label, the values it was opened
 * with, and each panel's saved state. New Data Browser's View Content and ▣ Phema content's View Content both draw it,
 * so neither shows the snapshot's JSON.
 *
 * `value` is the Terminal's summary of one snapshot (GET /api/phema-snapshots/<id>). The caller gives its own way to
 * write words in the window's language: `label(tag, key)` makes an element showing that message, `attribute(node, name,
 * key)` sets an attribute to one, and `when(seconds)` writes a saved time. `parameter(key)` names a value worth
 * showing, or returns nothing for one the open form does not ask for. */
export const PANEL_STATUS={ready:'Ready',partial:'Partial',pending:'Content pending',resolving:'Resolving content',unavailable:'Unavailable',
 failed:'Unavailable',blocked:'Approval required'};

const shown=value=>Array.isArray(value)?value.map(shown).join(', '):value&&typeof value==='object'?Object.entries(value).map(([k,v])=>k+' '+shown(v)).join(', '):String(value??'');
const plain=(tag,text)=>{const node=document.createElement(tag);node.textContent=text;return node;};

export function snapshotTables(value,{label,attribute,when,parameter=()=>null,savedAt=null}){
 const facts=document.createElement('table');attribute(facts,'aria-label','Snapshot');
 const fact=(name,text)=>{const row=document.createElement('tr');row.append(label('th',name),plain('td',text));facts.append(row);};
 fact('Saved at',when(value?.capturedAt||savedAt));if(value?.label)fact('Label',value.label);
 // A value a view keeps itself (a tab, a chart range) is not shown, as the open form does not show it, and no value reads
 // "[object Object]".
 for(const [key,current] of Object.entries(value?.parameters||{})){const name=parameter(key);if(name)fact(name,shown(current));}
 const panels=document.createElement('table');attribute(panels,'aria-label','Panels');
 const head=document.createElement('tr');for(const title of ['Panel','Status','Rows'])head.append(label('th',title));panels.append(head);
 for(const panel of value?.panels||[]){
  const row=document.createElement('tr');
  row.append(label('td',panel.title||panel.id),label('td',PANEL_STATUS[panel.status]||String(panel.status||'')),plain('td',panel.rows==null?'—':String(panel.rows)));
  panels.append(row);
 }
 return [facts,panels];
}
