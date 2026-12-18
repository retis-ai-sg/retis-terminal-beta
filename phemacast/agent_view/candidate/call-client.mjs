/* The media client the container loads only when a view joins a call (call.mjs): LiveKit's browser SDK (Apache-2.0),
 * pinned in the Terminal's agent-view tools. host_releases.capture() builds it into its own file beside host.mjs, with
 * its notices, so a page that never calls never loads it. Only what call.mjs uses is exported. */
export {Room,RoomEvent,Track} from 'livekit-client';
