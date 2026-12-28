/* A call's background and noise effects, made in the person's own page before their picture and sound leave it
 * (docs/plans/forum-call-effects.md). The container loads this file only when the person turns an effect on (call.mjs):
 * host_releases.capture() builds it from the agent-view tools' pinned packages only, with their notices, beside the files
 * it needs, which it names here by size and SHA-256 (PHEMACAST_EFFECT_FILES):
 * - the background: LiveKit's track-processors (Apache-2.0) with MediaPipe's tasks-vision (Apache-2.0) and its selfie
 *   segmenter model (Apache-2.0), on the page's graphics (WebGL);
 * - noise removal: RNNoise (BSD-3-Clause) in an AudioWorklet, through web-noise-suppressor (MIT).
 * Nothing is fetched from anywhere but the host release's own files, and nothing is sent anywhere. */
import {BackgroundProcessor,supportsBackgroundProcessors} from '@livekit/track-processors';
import {RnnoiseWorkletNode} from '@sapphi-red/web-noise-suppressor';

const FILES=typeof PHEMACAST_EFFECT_FILES==='undefined'?{}:PHEMACAST_EFFECT_FILES;
const BLUR_RADIUS=12;
// The smallest module that uses WebAssembly's SIMD: MediaPipe's file needs it, and only that build is carried.
const SIMD=new Uint8Array([0,97,115,109,1,0,0,0,1,5,1,96,0,1,123,3,2,1,0,10,10,1,8,0,65,0,253,15,253,98,11]);

const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
/** One of the release's effect files, read only while its size and digest are the ones captured with this module. */
export async function verified(base,name){
 const entry=FILES[name];if(!entry)throw Error('This host release carries no '+name+'.');
 const response=await fetch(base+name,{credentials:'omit',redirect:'error',cache:'force-cache'});
 if(!response.ok)throw Error('The call effects are unavailable.');
 const bytes=new Uint8Array(await response.arrayBuffer());
 if(bytes.length!==entry.bytes||hex(await crypto.subtle.digest('SHA-256',bytes))!==entry.digest)throw Error('The call effects changed.');
 return bytes;
}
/** Whether this page can change the camera's background: the library's own check, WebGL 2 and WebAssembly's SIMD. */
export function canBackground(){
 try{return !!FILES['vision_wasm_internal.wasm']&&supportsBackgroundProcessors()&&WebAssembly.validate(SIMD);}catch{return false;}
}
/** Whether this page can remove noise from the microphone: an AudioWorklet in a 48 kHz audio context. */
export function canNoise(){return !!FILES['rnnoise-worklet.js']&&typeof globalThis.AudioWorkletNode==='function'&&typeof globalThis.AudioContext==='function';}
/** How LiveKit's processor takes a choice: blur, a picture by its address (a background of the release or the person's
 * own, as a data: address), or nothing. */
export function mode(choice){
 if(choice?.background==='blur')return {mode:'background-blur',blurRadius:BLUR_RADIUS};
 if(typeof choice?.image==='string'&&choice.image)return {mode:'virtual-background',imagePath:choice.image};
 return {mode:'disabled'};
}
/** The camera's background processor for a choice (`{background, image}`), set on the camera's track before it is sent.
 * `onFrame(ms)` hears how long each picture took. Its model comes checked from the release; MediaPipe's WebAssembly and
 * its loader come from the release's own route, which checks them on every read. */
export async function backgroundProcessor({base,choice,onFrame=()=>{}}){
 if(!canBackground())throw Error('unsupported');
 const model=await verified(base,'selfie_segmenter.tflite');
 return BackgroundProcessor({...mode(choice),maxFps:24,assetPaths:{tasksVisionFileSet:base.replace(/\/$/,'')},
  segmenterOptions:{modelAssetPath:undefined,modelAssetBuffer:model,delegate:'GPU'},
  onFrameProcessed:stats=>{try{onFrame(Number(stats?.processingTimeMs)||0);}catch{}}});
}
/** Change a running background processor to another choice, without a new track. */
export async function switchBackground(processor,choice){await processor.switchTo(mode(choice));}
/** The microphone's noise processor: LiveKit's audio TrackProcessor shape around RNNoise in an AudioWorklet. The track
 * the call sends becomes the cleaned one; the person's own microphone track stays as it is (captions copy it). */
export function noiseProcessor({base}){
 let binary=null,added=null;
 const processor={name:'rnnoise',processedTrack:undefined,
  async init({track,audioContext}){
   if(!canNoise())throw Error('unsupported');
   binary??=await verified(base,'rnnoise_simd.wasm').catch(()=>verified(base,'rnnoise.wasm'));
   // A worklet module is the release's own file, checked by its route; its WebAssembly comes from here, checked.
   added??=audioContext.audioWorklet.addModule(base+'rnnoise-worklet.js');await added;
   if(audioContext.state!=='running')await audioContext.resume().catch(()=>{});
   const source=audioContext.createMediaStreamSource(new MediaStream([track]));
   const node=new RnnoiseWorkletNode(audioContext,{wasmBinary:binary.slice().buffer,maxChannels:1});
   const sink=audioContext.createMediaStreamDestination();source.connect(node);node.connect(sink);
   processor.graph={source,node,sink};processor.processedTrack=sink.stream.getAudioTracks()[0];
  },
  async restart(options){await processor.destroy();added=null;await processor.init(options);},
  async destroy(){
   const graph=processor.graph;processor.graph=null;if(!graph)return;
   try{graph.source.disconnect();graph.node.disconnect();graph.node.destroy?.();}catch{}
   processor.processedTrack?.stop();processor.processedTrack=undefined;
  }};
 return processor;
}
