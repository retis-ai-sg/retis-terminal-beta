/* The one name LiveKit's track-processors takes from livekit-client: a logger. call-effects.mjs is built with this file in
 * livekit-client's place (host_releases.build_call_effects), so the effects carry no second copy of the call client. Its
 * loggers write warnings and errors to the page's console and drop the rest, unless a level is set, as loglevel's do. */
const LEVELS=['trace','debug','info','warn','error','silent'];
const loggers=new Map();
export function getLogger(name){
 if(loggers.has(name))return loggers.get(name);
 let level=3,chosen=false;
 const logger={name,
  methodFactory:method=>(...args)=>console[method]?.(...args),
  getLevel:()=>level,
  setLevel(value){chosen=true;level=typeof value==='number'?value:Math.max(0,LEVELS.indexOf(String(value)));logger.rebuild();},
  // A default gives way to a level already set.
  setDefaultLevel(value){if(chosen)return;level=typeof value==='number'?value:Math.max(0,LEVELS.indexOf(String(value)));logger.rebuild();},
  rebuild(){for(const [index,method] of LEVELS.slice(0,5).entries())logger[method]=index>=level?logger.methodFactory(method,level,name):()=>{};}};
 logger.rebuild();loggers.set(name,logger);return logger;
}
