/** Captions that keep listening (Forum captions): while the person is in a call and turned captions on with their own
 * press, the container turns what they say into text, sentence by sentence, until they turn it off or leave.
 *
 * - Only the person's own microphone, from the call they are in, and only while it is on. The room keeps hearing them.
 * - A sentence goes to one place. By default that is the speech-to-text program on this computer (`speech.transcribe`,
 *   as for `listen`), and the view gets its text. Or, after the person's yes on the container's own card, which names the
 *   company, it goes to the view's own agent through a reference the view's reviewed Phema declares (`through`); the
 *   view gets the agent's answer. The view never gets sound, and nothing is kept: a sentence is dropped once answered.
 * - Who did not agree is never turned into text: a sentence is dropped when anyone the view doesn't name in `with` spoke
 *   during it (one cut while the person still speaks waits a moment, since who spoke comes late), or while the container reads a text aloud or answers a question asked by voice.
 * - The call's bar says so while captions are on. Muting, or `wait` (nobody is there to read), records nothing.
 * Generic: no agent's names, operations or services. */
export const CAPTION_LIMITS={pieceMs:12000,silenceMs:700,rotateMs:3000,marginMs:500,leastMs:300,tickMs:50,bytes:200000,bits:32000,queue:4,lines:12,failures:3,answerMs:30000,
 level:.012,keys:250,company:80,reference:128};
const LANGUAGE=text=>/^zh/i.test(text)?'zh-TW':/^en/i.test(text)?'en':'auto';
/** What the view asks: {on, wait, language, with, company, through:{reference, input}}. */
export function captionRequest(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||typeof value.on!=='boolean')throw Error('Say whether captions are on: on true or false.');
 if(!value.on)return {on:false};
 const keys=value.with??[];
 if(!Array.isArray(keys)||keys.length>CAPTION_LIMITS.keys||keys.some(key=>typeof key!=='string'||key.length>128))throw Error('Name who else agreed to captions by their keys in the call.');
 const out={on:true,wait:value.wait===true,language:LANGUAGE(String(value.language||'')),with:new Set(keys),through:null,company:''};
 if(value.through!=null){
  const {reference,input}=value.through,company=typeof value.company==='string'?value.company.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,' ').trim().slice(0,CAPTION_LIMITS.company):'';
  if(typeof reference!=='string'||!reference||reference.length>CAPTION_LIMITS.reference||!input||typeof input!=='object'||Array.isArray(input)||
   !input.parameters||typeof input.parameters!=='object'||Array.isArray(input.parameters)||JSON.stringify(input).length>4000)throw Error('Name the reference and the input that take a sentence.');
  if(!company)throw Error('Name the company that turns speech into text.');
  out.through={reference,input:JSON.parse(JSON.stringify(input))};out.company=company;
 }
 return out;
}
/** Cuts one microphone into sentences. `level()` answers how loud it is now, 0 to 1; `others()` whether somebody who did
 * not agree is speaking, or something else is heard; `off()` whether nothing may be recorded now. `piece(clip)` takes
 * each finished sentence: {blob, speaking}. */
export class Sentences {
 constructor({track,Recorder,level,others,off,speaking,piece,now=()=>performance.now()}){
  Object.assign(this,{track,Recorder,level,others,off,speaking,piece,now});this.current=null;this.ending=new Set();this.stopped=false;
  this.timer=setInterval(()=>this.tick(),CAPTION_LIMITS.tickMs);
 }
 open(){
  const recorder=new this.Recorder(new MediaStream([this.track]),{audioBitsPerSecond:CAPTION_LIMITS.bits}),chunks=[];
  const current={recorder,chunks,size:0,from:this.now(),spoke:0,last:0,spoiled:false,speaking:new Set()};
  recorder.ondataavailable=event=>{if(event.data?.size){current.size+=event.data.size;chunks.push(event.data);}};
  recorder.start();this.current=current;return current;
 }
 // Ends the clip being recorded; only one the person spoke in, with nobody else's words in it, goes on.
 close(keep){
  const current=this.current;if(!current)return;this.current=null;
  const good=keep&&!current.spoiled&&current.spoke>=CAPTION_LIMITS.leastMs;
  // Who spoke at its very end may be told only after it ended: what has not been quiet that long waits (`tick` looks on).
  const wait=good?Math.max(0,CAPTION_LIMITS.marginMs-(this.now()-current.last)):0;if(wait)this.ending.add(current);
  current.recorder.onstop=()=>{
   const chunks=current.chunks.splice(0);
   const hand=()=>{this.ending.delete(current);
    if(good&&!current.spoiled&&!this.stopped&&current.size&&current.size<=CAPTION_LIMITS.bytes)this.piece({blob:new Blob(chunks,{type:current.recorder.mimeType||'audio/webm'}),speaking:[...current.speaking]});};
   if(wait)setTimeout(hand,wait);else hand();
  };
  try{current.recorder.stop();}catch{}
 }
 tick(){
  if(this.stopped)return;
  if(this.ending.size&&this.others())for(const clip of this.ending)clip.spoiled=true;
  if(this.off()){this.close(false);return;}
  // Somebody else's words before the person says anything only start the clip anew.
  const now=this.now(),theirs=this.others();if(!theirs&&this.current?.spoiled&&!this.current.last)this.close(false);
  const current=this.current||this.open();
  if(this.level()>=CAPTION_LIMITS.level){current.spoke+=CAPTION_LIMITS.tickMs;current.last=now;}
  for(const key of this.speaking())current.speaking.add(key);
  if(theirs)current.spoiled=true;
  const quiet=current.last?now-current.last:0;
  if(current.last&&quiet>=CAPTION_LIMITS.silenceMs||now-current.from>=CAPTION_LIMITS.pieceMs)this.close(true);
  else if(!current.last&&now-current.from>=CAPTION_LIMITS.rotateMs)this.close(false);
 }
 stop(){if(this.stopped)return;this.stopped=true;clearInterval(this.timer);this.close(false);}
}
/** How loud a microphone is, 0 to 1, read when asked. */
export function loudness(track,Context=globalThis.AudioContext||globalThis.webkitAudioContext){
 const context=new Context(),source=context.createMediaStreamSource(new MediaStream([track])),meter=context.createAnalyser();
 meter.fftSize=1024;source.connect(meter);context.resume?.();const wave=new Float32Array(meter.fftSize);
 return {level(){meter.getFloatTimeDomainData(wave);let sum=0;for(const x of wave)sum+=x*x;return Math.sqrt(sum/wave.length);},
  close(){try{source.disconnect();}catch{}context.close?.().catch?.(()=>{});}};
}
