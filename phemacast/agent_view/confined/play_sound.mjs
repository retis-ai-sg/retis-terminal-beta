/** Plays one short sound the view already holds, such as a sample of a voice, after the person's own press in the view.
 * The press readies the player (`ready`), since the view may first have to fetch the sound; the sound must follow within
 * SOUND_LIMITS.after. One at a time: a new one, or `stop`, ends the one before. It is decoded and played here, in the
 * frame, and goes nowhere else; the view learns only how long it lasts. */
export const SOUND_LIMITS={bytes:1500000,seconds:20,after:30000};
let player=null,playing=null,pressedAt=-Infinity;
const stop=()=>{const was=playing;playing=null;try{was?.stop();}catch{}};
export function dropSound(){stop();const was=player;player=null;pressedAt=-Infinity;Promise.resolve(was?.close?.()).catch(()=>{});}
export async function playSound(value,pressed){
 if(value?.stop===true){stop();return {playing:false};}
 if(value?.ready===true){
  if(!pressed)throw Error('Play a sound from your own press in the view.');
  pressedAt=performance.now();stop();player=player||new AudioContext();player.resume().catch(()=>{});return {ready:true};}
 if(!player||performance.now()-pressedAt>SOUND_LIMITS.after)throw Error('Play a sound from your own press in the view.');
 pressedAt=-Infinity;
 const data=typeof value?.data==='string'?value.data:'';
 if(!data||data.length>SOUND_LIMITS.bytes*4/3+4)throw Error('Play a sound of up to 1.5 MB.');
 let sound;try{sound=await player.decodeAudioData(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer);}
 catch{throw Error('This device can\'t play this sound.');}
 if(!player)return {playing:false};
 stop();const source=player.createBufferSource();source.buffer=sound;source.connect(player.destination);
 source.onended=()=>{if(playing===source)playing=null;};playing=source;source.start(0,0,SOUND_LIMITS.seconds);
 return {playing:true,seconds:Math.min(SOUND_LIMITS.seconds,sound.duration)};
}
