/** Authorized Plaza publication metadata, refreshed without retrieving data. */
const freeze = (value) => {
  Object.values(value).forEach((item) => { if (item && typeof item === 'object') freeze(item); });
  return Object.freeze(value);
};

export let PLAZA_PUBLISHERS = [];

const pulse = (id, name, description, publisherId, category, schema, fields, mode, templates) => ({
  id, name, description, publisherId, category, schema, fields, mode, templates,
});

// The whole pulse records this window has read by id, and the publishers it has seen. Plaza never lists every agent's
// pulses (AGENTS.md, Plaza directory search): pickers search as the person types and read the chosen pulse by its id.
export let PLAZA_PULSES = [];
export let CATALOG_STATUS = {warnings:[], loadedAt:null, error:''};
export function setPulseCatalog(catalog){PLAZA_PULSES=(catalog.pulses||[]).filter(p=>!p.summary);PLAZA_PUBLISHERS=catalog.publishers||[];CATALOG_STATUS={warnings:catalog.warnings||[],loadedAt:Date.now(),error:''};}
/** Add what a read or a search returned: whole records replace earlier ones; a search's summaries add publishers only. */
export function rememberPulses(catalog){
  const byId=(list,items)=>{const map=new Map(list.map(item=>[item.id,item]));for(const item of items||[])map.set(item.id,item);return [...map.values()];};
  PLAZA_PULSES=byId(PLAZA_PULSES,(catalog.pulses||[]).filter(p=>!p.summary));PLAZA_PUBLISHERS=byId(PLAZA_PUBLISHERS,catalog.publishers);
}
export function setCatalogError(error){CATALOG_STATUS={...CATALOG_STATUS,error:String(error)};}
export function pulseStatus(pulse) {
  return [pulse.activity || 'Activity unknown', pulse.executable === false ? 'Catalog only' : pulse.executable === true ? 'Executable' : 'Execution unknown', pulse.access || 'Access unchecked'].join(' · ');
}

/** Filter pulses (a search's answer, or the records this window has read) by the picker's choices. */
export function filterPulses({ query = '', publisherType = '', publisherId = '', category = '', mode = '', activity = '', executable = '' } = {}, pulses = PLAZA_PULSES) {
  const terms = typeof query === 'string' ? query.toLowerCase().trim().split(/\s+/).filter(Boolean) : [];
  return pulses.filter((entry) => {
    const publisher = PLAZA_PUBLISHERS.find((item) => item.id === entry.publisherId) || {name:"Unavailable publisher"};
    if (publisherType && publisher.type !== publisherType) return false;
    if (publisherId && publisher.id !== publisherId) return false;
    if (category && entry.category !== category) return false;
    if (mode && entry.mode !== mode) return false;
    if (activity && entry.activity !== activity) return false;
    if (executable && entry.executable !== (executable === 'true')) return false;
    const haystack = [entry.name, entry.title, entry.description, entry.category, entry.schema, publisher.name, entry.publisherId, ...(entry.fields || []), ...(entry.templates || [])].join(' ').toLowerCase();
    return terms.every((term) => haystack.includes(term));
  });
}

export {TEMPLATE_GEOMETRY_EPSILON,validTemplatePosition,templatePositionsOverlap} from './layout-geometry.js';
