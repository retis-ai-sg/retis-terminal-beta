// 終端設定 → 連線 → 在這台電腦上 → 開啟 Retis MAS 管理員 (attas-terminal#254, Alvin: "Yes, add it"): the Retis MAS Manager
// this computer announces opens its own page, as New Data Browser opens it, from this Terminal's library: the page the
// running Manager ships (`local:`), else the copy this Terminal bundles (seed_phemas/mas-manager.json). Nothing here
// knows what the Manager does; it is found by the kind it announces.
export const MANAGER_KIND='manager';
export const MANAGER_KEYS=Object.freeze(['local:mas-manager','bundled:mas-manager']);

/** Whether local discovery lists a Retis MAS Manager on this computer now. */
export const announced=resources=>(Array.isArray(resources)?resources:[]).some(row=>row?.kind===MANAGER_KIND);

/** The Manager's page and its library key, or null when this Terminal keeps no copy. */
export async function managerPage(request){
 const listed=(await request('/api/kept-phemas'))?.phemas||[];
 const row=MANAGER_KEYS.map(key=>listed.find(item=>item?.source?.key===key)).find(Boolean);
 if(!row)return null;
 const kept=await request('/api/kept-phemas/'+encodeURIComponent(row.id));
 return kept?.phema&&typeof kept.phema==='object'?{phema:kept.phema,key:row.source.key}:null;
}
