/**
 * Bar replay for the chart kit ("phemacast:chart/1"): the chart is drawn as it stood at one time, with every later row
 * left out, and steps forward a bar at a time or plays at a chosen speed. Rows are cut by each series' own time field,
 * so indicators computed over the whole history show only what was known by then. chart.mjs keeps the replay and
 * redraws; this module only checks it and cuts the rows.
 */
import {finite,seriesPoints} from './chart-math.mjs';

/** Bars a second while a replay plays. */
export const REPLAY_SPEEDS=Object.freeze([1,3,10]);

/** A replay as the kit keeps it, {at: epoch ms, playing, speed}, or null when there is none. */
export function replayOf(value){
  const at=Number(value?.at);
  if(!value||typeof value!=='object'||!finite(at))return null;
  return {at,playing:value.playing===true,speed:REPLAY_SPEEDS.includes(value.speed)?value.speed:REPLAY_SPEEDS[0]};
}
/** The next speed after `speed`, round again to the first. */
export const nextSpeed=speed=>REPLAY_SPEEDS[(REPLAY_SPEEDS.indexOf(speed)+1)%REPLAY_SPEEDS.length];

const timeOf=value=>{
  if(typeof value==='number')return value;
  if(typeof value!=='string')return NaN;
  const text=value.trim();return /^-?\d+(\.\d+)?$/.test(text)?Number(text):Date.parse(text);
};
/** Each dataset's rows up to `at` (inclusive) by every time field its series read; datasets no series reads pass. */
export function cutData(description,data,at){
  const fields=new Map();
  for(const panel of Array.isArray(description?.panels)?description.panels:[])
    for(const s of Array.isArray(panel?.series)?panel.series:[]){
      if(!fields.has(s?.dataset))fields.set(s?.dataset,new Set());fields.get(s?.dataset).add(s?.x||'timestamp');}
  const cut={};
  for(const [id,rows] of Object.entries(data||{})){
    const own=fields.get(id);
    cut[id]=own&&Array.isArray(rows)?rows.filter(row=>[...own].every(field=>!(timeOf(row?.[field])>at))):rows;
  }
  return cut;
}
/** Every time any series draws, sorted and distinct: the bars a replay steps through. */
export function replayTimes(description,data){
  const times=new Set();
  for(const panel of Array.isArray(description?.panels)?description.panels:[])
    for(const s of Array.isArray(panel?.series)?panel.series:[])for(const point of seriesPoints(data?.[s?.dataset],s))times.add(point.x);
  return [...times].sort((a,b)=>a-b);
}
/** The first time after `at`, or null at the end. */
export function nextTime(times,at){
  for(const time of times)if(time>at)return time;
  return null;
}
