import {normalizeNamedLists} from './input-state.js';
/** Preserve legacy opaque values; application publishers own validation. */
export const normalizeInstrumentOverrides=normalizeNamedLists;
export function browserDesign(design){return structuredClone(design);}
/** A Browser's symbol in its labels (the Windows menu, window titles, its title bar): the one its current values chose,
 * else its design's default, read from the generic parameter a Phema names it with: ticker, tickers, instruments or
 * portfolioId. A list shows its first two and how many more. Nothing here knows what a Phema is for; 個股頁 names its
 * stock with `instruments`, which this did not read. */
const SYMBOL_PARAMETERS=['ticker','tickers','instruments','portfolioId'];
function symbolText(value){
 if(typeof value==='string')return value.trim();
 if(!Array.isArray(value))return '';
 const listed=value.filter(item=>typeof item==='string'&&item.trim()).map(item=>item.trim());
 return listed.slice(0,2).join(' / ')+(listed.length>2?' +'+(listed.length-2):'');
}
export function browserSymbol(b){
 const values=b?.parameterValues&&typeof b.parameterValues==='object'?b.parameterValues:{},params=b?.design?.params||{};
 for(const read of [name=>values[name],name=>params[name]?.default])
  for(const name of SYMBOL_PARAMETERS){const text=symbolText(read(name));if(text)return text.slice(0,80);}
 return '';
}
