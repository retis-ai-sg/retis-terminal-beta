/* The container's one call capability (Forum plan V8, docs/plans/forum-agent.md "Voice and video").
 *
 * A view asks its container to join a room on its site's media server. The view never touches media:
 * - the container asks the person, on its own card, before the microphone, camera or screen turns on;
 * - the container holds the WebRTC connection here, in its own page, outside the view's confined frame;
 * - the container draws the video tiles in its own layer, over the place the view marks (`call.place(element)`);
 * - the view hears only the call's state: who is in, who speaks, who is muted and whose camera or screen is on.
 *
 * The connection goes only to a media server the view's reviewed manifest declares (`phemacast:calls`), with the
 * short-lived room ticket the view's agent gave it. One call at a time in a container page. The call ends when the view
 * closes, reloads or leaves, and when the person presses Leave on the container's own bar, which the view can't hide.
 * A view that joins another room of the same media server while its call is on moves the call there (`moves` in the
 * state): the card asks only for what the person hasn't allowed in this call yet. Leaving ends what they allowed.
 * The media client (LiveKit's browser SDK, Apache-2.0) is loaded only when a call starts (`client()`).
 *
 * The call's pictures may have a media room of their own, beside the voices (`video({server, ticket, camera, screen,
 * watch})`), so that the media server itself holds what each person may show and watch. It opens when the person first
 * shows or watches, ends when they do neither and with the call, and is never joined without the call. A camera asks the
 * first time and a screen every time; watching turns nothing of the person's on, so it doesn't ask. The view may mark a
 * place for each picture (`call.place([{element, key, what}])`) instead of one for them all; the container draws each
 * one there with the person's own name, and leaves out one the view shows something over.
 *
 * Call speech: while the person is in a call, the view may also ask the container to listen and to speak.
 * - `listen({on, language})`: after the person's own press, the container records their microphone, for at most 30
 *   seconds, and shows ● Listening on its bar. It gives the clip to the speech-to-text program on this computer that
 *   its own adapter names (`speech.transcribe`, Local Voice through the Terminal), then drops it; the view gets only text.
 * - `say({text, lang})`: the container reads one text at a time aloud with this device's own voices (`localService`),
 *   never a network voice, and shows Stop on its bar. Deafen silences it. The view hears when it starts and, through the
 *   call's state (`me.reading`), when it ends.
 * - `caption({on, ...})`: after the person's own press, the container keeps turning what they say into text until they
 *   turn it off or leave (captions.mjs, which says what is recorded, where it goes and what is never turned into text).
 *   The view reads the lines in the call's state (`captions`).
 *
 * Background and noise (docs/plans/forum-call-effects.md): `effects({open: true})`, after the person's own press, opens
 * the container's own panel (effects.mjs), where they choose a blurred background, one of the release's pictures or their
 * own, and noise removal (on at first). The container makes them in this page (call-effects.mjs, loaded only when one is
 * on) before the camera's picture and the microphone's sound are sent: a background is set on the camera's track before
 * it is published, and a camera whose chosen background can't start isn't sent. The choice stays on this device
 * (`effects.keep`, else this browser's own storage); the view hears only what is chosen and on (`effects` in the state).
 * A background too slow for the device turns off for the rest of the call, and the state says why (`off`).
 *
 * Cameras (Alvin, 2026-12-28: "when use Mac + iphone as camera, add a picker"): `camera({open: true})`, after the person's
 * own press, opens the container's own list of this device's cameras (an iPhone's camera on a Mac, or an iPhone's front
 * and back cameras), where they choose the one the call takes. A camera already on switches in place. The view hears
 * only how many cameras there are (`cameras` in the state), never their names. The choice lasts while this page is open
 * and is kept nowhere.
 *
 * Microphone and speaker (Alvin, 2026-12-29: "add voice input/output device in voice and meeting", release 0.3.5):
 * `devices({open: true, kind})`, after the person's own press, opens the container's own list of this device's
 * microphones (`kind: 'microphone'`) or speakers and headphones (`kind: 'speaker'`). A microphone switches in place, with
 * its noise removal, without leaving the room; a speaker takes every voice of the call at once (`setSinkId`). Speakers are
 * offered only where this browser can choose one, never a choice that does nothing. The view hears only how many there are
 * (`microphones`, `speakers` in the state), never their names. The choice stays on this device, as the call's effects do
 * (AGENTS.md, Forum call devices): only each device's own id, in this browser's own storage (`deviceKeep`). A chosen one
 * that is taken away during the call gives way to the system's default, and the state says so (`unplugged`). */
import {CAPTION_LIMITS,captionRequest,loudness,Sentences} from './captions.mjs';
import {BACKGROUNDS,Slowness,browserKeep,effectWord,effectsChoice,effectsPanel,effectsRequest,pictureData} from './effects.mjs';
const UNSAFE=/[\u0000-\u001f\u007f-\u009f‪-‮⁦-⁩]/g;
/** The work's answer, or an error with `message` once `ms` have passed without one; `late` gets an answer that comes after. */
export function within(work,ms,message,late=()=>{}){
 let timer,over=false;
 const limit=new Promise((_,no)=>{timer=setTimeout(()=>{over=true;no(Error(message));},ms);});
 return Promise.race([Promise.resolve(work).then(value=>{if(over)late(value);return value;}),limit]).finally(()=>clearTimeout(timer));
}
const MEDIA=['microphone','camera','screen'];
// consentMs: the card says no by itself before the frame's own 35-second wait for an answer runs out.
export const CALL_LIMITS={people:250,tiles:12,name:80,key:128,ticket:4096,minTile:{width:96,height:54},minPicture:{width:32,height:24},consentMs:30000,publishMs:6000,
 // The pictures' room: its media server answers a connect and each picture sent within these, or the wait ends with an
 // error and the camera or screen is stopped (Alvin, 2026-12-28: "the forum app hang, can't stop sharing").
 connectMs:20000,sendMs:20000,
 // Call speech: a clip of at most 30 seconds and 700 KB (Local Voice's own limits), held at most 10 seconds after it
 // stops; an answer from the speech program within 25 seconds, before the frame's 35-second wait; 1,000 characters read.
 listenMs:30000,clipBytes:700000,clipHoldMs:10000,transcribeMs:25000,text:4000,say:1000,voicesMs:1000,
 // Cameras the container lists for the person, at most.
 cameras:12,devices:12,deviceId:256,
 // Media servers whose Allow one site's account keeps on this device, at most.
 allowHosts:20};
/** How the call's pictures are taken and sent in their own room: a camera at most 540p, a shared screen at most 1080p. */
const SENDS={camera:{source:'Camera',capture:{audio:false,video:{resolution:{width:960,height:540,frameRate:24}}},
  publish:{simulcast:true,videoEncoding:{maxBitrate:800000,maxFramerate:24}}},
 screen:{source:'ScreenShare',capture:{audio:false,resolution:{width:1920,height:1080,frameRate:15}},
  publish:{simulcast:false,screenShareEncoding:{maxBitrate:1200000,maxFramerate:15}}}};
/** The container's own words in a call, in the viewer's language. */
const WORDS={
 unavailable:{en:"This Terminal can't make calls.",'zh-Hant':'此終端無法通話。','zh-Hans':'此终端无法通话。',ja:'このターミナルでは通話できません。',es:'Este terminal no puede hacer llamadas.',fr:'Ce terminal ne peut pas passer d’appels.'},
 confined:{en:'Only a confined view may start a call.','zh-Hant':'只有受限畫面可以開始通話。','zh-Hans':'只有受限画面可以开始通话。',ja:'通話を開始できるのは制限付きビューだけです。',es:'Solo una vista confinada puede iniciar una llamada.',fr:'Seule une vue confinée peut lancer un appel.'},
 undeclared:{en:"This view didn't declare calls.",'zh-Hant':'此畫面未宣告通話。','zh-Hans':'此画面未声明通话。',ja:'このビューは通話を宣言していません。',es:'Esta vista no declaró llamadas.',fr:'Cette vue n’a pas déclaré d’appels.'},
 server:{en:"This view didn't declare that media server.",'zh-Hant':'此畫面未宣告該媒體伺服器。','zh-Hans':'此画面未声明该媒体服务器。',ja:'このビューはそのメディアサーバーを宣言していません。',es:'Esta vista no declaró ese servidor multimedia.',fr:'Cette vue n’a pas déclaré ce serveur multimédia.'},
 media:{en:"This view didn't declare that kind of media.",'zh-Hant':'此畫面未宣告此類媒體。','zh-Hans':'此画面未声明此类媒体。',ja:'このビューはその種類のメディアを宣言していません。',es:'Esta vista no declaró ese tipo de medio.',fr:'Cette vue n’a pas déclaré ce type de média.'},
 ticket:{en:'Give the room ticket your agent issued.','zh-Hant':'請提供代理人發出的房間通行證。','zh-Hans':'请提供代理人发出的房间通行证。',ja:'エージェントが発行したルームチケットを渡してください。',es:'Da el pase de sala que emitió tu agente.',fr:'Donnez le ticket de salle émis par votre agent.'},
 busy:{en:"You're already in a call in another window. Leave it first.",'zh-Hant':'您已在另一個視窗通話中。請先離開。','zh-Hans':'您已在另一个窗口通话中。请先离开。',ja:'別のウィンドウで通話中です。先に退出してください。',es:'Ya estás en una llamada en otra ventana. Sal de ella primero.',fr:'Vous êtes déjà en appel dans une autre fenêtre. Quittez-le d’abord.'},
 none:{en:"You're not in a call.",'zh-Hant':'您目前不在通話中。','zh-Hans':'您目前不在通话中。',ja:'通話中ではありません。',es:'No estás en una llamada.',fr:'Vous n’êtes pas en appel.'},
 declined:{en:"You didn't allow it.",'zh-Hant':'您未允許。','zh-Hans':'您未允许。',ja:'許可されませんでした。',es:'No lo permitiste.',fr:'Vous ne l’avez pas autorisé.'},
 blocked:{en:'The browser or app blocked it. Allow it in its settings.','zh-Hant':'瀏覽器或應用程式已封鎖。請在其設定中允許。','zh-Hans':'浏览器或应用程序已阻止。请在其设置中允许。',ja:'ブラウザーまたはアプリがブロックしました。設定で許可してください。',es:'El navegador o la app lo bloqueó. Permítelo en su configuración.',fr:'Le navigateur ou l’app l’a bloqué. Autorisez-le dans ses réglages.'},
 failed:{en:"The call couldn't connect.",'zh-Hant':'無法連線通話。','zh-Hans':'无法连接通话。',ja:'通話に接続できませんでした。',es:'No se pudo conectar la llamada.',fr:'L’appel n’a pas pu se connecter.'},
 ask:{en:'{view} asks to use your {media} in a call on {host}.','zh-Hant':'{view} 要求在 {host} 的通話中使用您的{media}。','zh-Hans':'{view} 请求在 {host} 的通话中使用您的{media}。',ja:'{view} が {host} の通話で{media}の使用を求めています。',es:'{view} pide usar tu {media} en una llamada en {host}.',fr:'{view} demande à utiliser votre {media} pendant un appel sur {host}.'},
 microphone:{en:'microphone','zh-Hant':'麥克風','zh-Hans':'麦克风',ja:'マイク',es:'micrófono',fr:'micro'},
 camera:{en:'camera','zh-Hant':'鏡頭','zh-Hans':'相机',ja:'カメラ',es:'cámara',fr:'caméra'},
 screen:{en:'screen','zh-Hant':'螢幕','zh-Hans':'屏幕',ja:'画面',es:'pantalla',fr:'écran'},
 and:{en:' and ','zh-Hant':'與','zh-Hans':'与',ja:'と',es:' y ',fr:' et '},
 listen:{en:'listening only','zh-Hant':'僅收聽','zh-Hans':'仅收听',ja:'聞くだけ',es:'solo escuchar',fr:'écoute seule'},
 allow:{en:'Allow','zh-Hant':'允許','zh-Hans':'允许',ja:'許可',es:'Permitir',fr:'Autoriser'},
 deny:{en:"Don't Allow",'zh-Hant':'不允許','zh-Hans':'不允许',ja:'許可しない',es:'No permitir',fr:'Ne pas autoriser'},
 kept:{en:"Your Allow is kept on this device, so you won't be asked again here. Take it back in the microphone or camera list.",'zh-Hant':'您的允許會保留在此裝置，之後不會再詢問。可在麥克風或鏡頭清單中收回。','zh-Hans':'您的允许会保留在此设备，之后不会再询问。可在麦克风或相机列表中收回。',ja:'許可はこのデバイスに保存され、ここで再び確認されることはありません。マイクまたはカメラの一覧で取り消せます。',es:'Tu permiso se guarda en este dispositivo y aquí no se te volverá a preguntar. Puedes retirarlo en la lista de micrófonos o cámaras.',fr:'Votre autorisation est gardée sur cet appareil : elle ne vous sera plus demandée ici. Vous pouvez la retirer dans la liste des micros ou des caméras.'},
 forget:{en:'Take back Allow','zh-Hant':'收回允許','zh-Hans':'收回允许',ja:'許可を取り消す',es:'Retirar permiso',fr:'Retirer l’autorisation'},
 forgotten:{en:"Taken back: you'll be asked next time.",'zh-Hant':'已收回，下次會再詢問您。','zh-Hans':'已收回，下次会再询问您。',ja:'取り消しました。次回は確認されます。',es:'Retirado: se te preguntará la próxima vez.',fr:'Retirée : elle vous sera demandée la prochaine fois.'},
 inCall:{en:'In a call','zh-Hant':'通話中','zh-Hans':'通话中',ja:'通話中',es:'En llamada',fr:'En appel'},
 mute:{en:'Mute','zh-Hant':'靜音','zh-Hans':'静音',ja:'ミュート',es:'Silenciar',fr:'Couper le micro'},
 unmute:{en:'Unmute','zh-Hant':'取消靜音','zh-Hans':'取消静音',ja:'ミュート解除',es:'Activar micrófono',fr:'Activer le micro'},
 cameraOn:{en:'Camera on','zh-Hant':'鏡頭開啟','zh-Hans':'相机开启',ja:'カメラオン',es:'Cámara activada',fr:'Caméra activée'},
 sharing:{en:'Sharing screen','zh-Hant':'正在分享螢幕','zh-Hans':'正在共享屏幕',ja:'画面を共有中',es:'Compartiendo pantalla',fr:'Partage d’écran'},
 sound:{en:'Play sound','zh-Hant':'播放聲音','zh-Hans':'播放声音',ja:'音声を再生',es:'Reproducir sonido',fr:'Activer le son'},
 leave:{en:'Leave','zh-Hant':'離開','zh-Hans':'离开',ja:'退出',es:'Salir',fr:'Quitter'},
 listening:{en:'Listening','zh-Hant':'聆聽中','zh-Hans':'聆听中',ja:'聞き取り中',es:'Escuchando',fr:'Écoute'},
 reading:{en:'Reading aloud','zh-Hant':'朗讀中','zh-Hans':'朗读中',ja:'読み上げ中',es:'Leyendo en voz alta',fr:'Lecture à voix haute'},
 stop:{en:'Stop','zh-Hant':'停止','zh-Hans':'停止',ja:'停止',es:'Detener',fr:'Arrêter'},
 noSpeech:{en:'Install Local Voice in Retis MAS Manager to ask by voice.','zh-Hant':'請在 Retis MAS Manager 安裝 Local Voice，即可用語音提問。','zh-Hans':'请在 Retis MAS Manager 安装 Local Voice，即可用语音提问。',ja:'音声で質問するには、Retis MAS Manager に Local Voice をインストールしてください。',es:'Instala Local Voice en Retis MAS Manager para preguntar por voz.',fr:'Installez Local Voice dans Retis MAS Manager pour poser vos questions à voix haute.'},
 micOff:{en:'Turn on your microphone to ask by voice.','zh-Hant':'請開啟麥克風再用語音提問。','zh-Hans':'请打开麦克风再用语音提问。',ja:'音声で質問するにはマイクをオンにしてください。',es:'Activa tu micrófono para preguntar por voz.',fr:'Activez votre micro pour poser une question à voix haute.'},
 notListening:{en:"You're not being listened to.",'zh-Hant':'目前沒有在聆聽。','zh-Hans':'目前没有在聆听。',ja:'聞き取りは行っていません。',es:'No se te está escuchando.',fr:'Vous n’êtes pas écouté.'},
 clipLarge:{en:'That was too long to ask in one go: at most 30 seconds.','zh-Hant':'太長了，一次最多 30 秒。','zh-Hans':'太长了，一次最多 30 秒。',ja:'長すぎます。一度に 30 秒までです。',es:'Fue demasiado largo: como máximo 30 segundos.',fr:'C’était trop long : 30 secondes au plus.'},
 slowVideo:{en:"The media server didn't answer, so your camera or screen didn't start. Try again.",'zh-Hant':'媒體伺服器沒有回應，你的鏡頭或螢幕沒有開始分享，請再試一次。','zh-Hans':'媒体服务器没有响应，你的摄像头或屏幕没有开始共享，请再试一次。',ja:'メディアサーバーが応答しなかったため、カメラまたは画面を開始できませんでした。もう一度お試しください。',es:'El servidor de medios no respondió, así que tu cámara o pantalla no se inició. Inténtalo de nuevo.',fr:'Le serveur média n’a pas répondu : votre caméra ou votre écran n’a pas démarré. Réessayez.'},
 chooseCamera:{en:'Choose a camera','zh-Hant':'選擇鏡頭','zh-Hans':'选择相机',ja:'カメラを選択',es:'Elige una cámara',fr:'Choisir une caméra'},
 cameraN:{en:'Camera {n}','zh-Hant':'鏡頭 {n}','zh-Hans':'相机 {n}',ja:'カメラ {n}',es:'Cámara {n}',fr:'Caméra {n}'},
 cameraFailed:{en:"That camera couldn't start. Choose another.",'zh-Hant':'這個鏡頭無法啟動，請選擇其他鏡頭。','zh-Hans':'这个相机无法启动，请选择其他相机。',ja:'このカメラを開始できませんでした。別のカメラを選んでください。',es:'Esa cámara no pudo iniciarse. Elige otra.',fr:'Cette caméra n’a pas pu démarrer. Choisissez-en une autre.'},
 noCameras:{en:'No camera found on this device.','zh-Hant':'這部裝置上沒有找到鏡頭。','zh-Hans':'这台设备上没有找到相机。',ja:'このデバイスにカメラが見つかりません。',es:'No se encontró ninguna cámara en este dispositivo.',fr:'Aucune caméra trouvée sur cet appareil.'},
 chooseMicrophone:{en:'Choose a microphone','zh-Hant':'選擇麥克風','zh-Hans':'选择麦克风',ja:'マイクを選択',es:'Elige un micrófono',fr:'Choisir un micro'},
 chooseSpeaker:{en:'Choose a speaker','zh-Hant':'選擇揚聲器','zh-Hans':'选择扬声器',ja:'スピーカーを選択',es:'Elige un altavoz',fr:'Choisir un haut-parleur'},
 systemDefault:{en:'System default','zh-Hant':'系統預設','zh-Hans':'系统默认',ja:'システムの既定',es:'Predeterminado del sistema',fr:'Par défaut du système'},
 systemDefaultOf:{en:'System default ({name})','zh-Hant':'系統預設（{name}）','zh-Hans':'系统默认（{name}）',ja:'システムの既定（{name}）',es:'Predeterminado del sistema ({name})',fr:'Par défaut du système ({name})'},
 microphoneN:{en:'Microphone {n}','zh-Hant':'麥克風 {n}','zh-Hans':'麦克风 {n}',ja:'マイク {n}',es:'Micrófono {n}',fr:'Micro {n}'},
 speakerN:{en:'Speaker {n}','zh-Hant':'揚聲器 {n}','zh-Hans':'扬声器 {n}',ja:'スピーカー {n}',es:'Altavoz {n}',fr:'Haut-parleur {n}'},
 deviceFailed:{en:"That device couldn't start. Choose another.",'zh-Hant':'這個裝置無法啟動，請選擇其他裝置。','zh-Hans':'这个设备无法启动，请选择其他设备。',ja:'このデバイスを開始できませんでした。別のデバイスを選んでください。',es:'Ese dispositivo no pudo iniciarse. Elige otro.',fr:'Cet appareil n’a pas pu démarrer. Choisissez-en un autre.'},
 noMicrophones:{en:'No microphone found on this device.','zh-Hant':'這部裝置上沒有找到麥克風。','zh-Hans':'这台设备上没有找到麦克风。',ja:'このデバイスにマイクが見つかりません。',es:'No se encontró ningún micrófono en este dispositivo.',fr:'Aucun micro trouvé sur cet appareil.'},
 noSpeakers:{en:'No speaker found on this device.','zh-Hant':'這部裝置上沒有找到揚聲器。','zh-Hans':'这台设备上没有找到扬声器。',ja:'このデバイスにスピーカーが見つかりません。',es:'No se encontró ningún altavoz en este dispositivo.',fr:'Aucun haut-parleur trouvé sur cet appareil.'},
 cameraDone:{en:'Done','zh-Hant':'完成','zh-Hans':'完成',ja:'完了',es:'Listo',fr:'Terminé'},
 slow:{en:"Local Voice didn't answer in time. Try again.",'zh-Hant':'Local Voice 未及時回應，請再試一次。','zh-Hans':'Local Voice 未及时响应，请再试一次。',ja:'Local Voice が時間内に応答しませんでした。もう一度お試しください。',es:'Local Voice no respondió a tiempo. Inténtalo de nuevo.',fr:'Local Voice n’a pas répondu à temps. Réessayez.'},
 captions:{en:'Captions on','zh-Hant':'字幕開啟','zh-Hans':'字幕开启',ja:'字幕オン',es:'Subtítulos activados',fr:'Sous-titres activés'},
 captionsOff:{en:'This container can\'t make captions here.','zh-Hant':'此處無法製作字幕。','zh-Hans':'此处无法制作字幕。',ja:'ここでは字幕を作成できません。',es:'Aquí no se pueden crear subtítulos.',fr:'Impossible de créer des sous-titres ici.'},
 captionsMic:{en:'Turn on your microphone to share captions.','zh-Hant':'請開啟麥克風再分享字幕。','zh-Hans':'请打开麦克风再分享字幕。',ja:'字幕を共有するにはマイクをオンにしてください。',es:'Activa tu micrófono para compartir subtítulos.',fr:'Activez votre micro pour partager des sous-titres.'},
 captionsAsk:{en:'{view} asks to turn your speech into captions with {company}. While captions are on and your microphone is on, what you say in this call is sent to {company}. This computer and the site keep none of the sound.','zh-Hant':'{view} 要求以 {company} 將您的語音轉成字幕。字幕開啟且麥克風開啟時，您在此通話中說的話會傳送給 {company}。此電腦與網站都不保留聲音。','zh-Hans':'{view} 请求使用 {company} 将您的语音转成字幕。字幕开启且麦克风开启时，您在此通话中说的话会发送给 {company}。此电脑与网站都不保留声音。',ja:'{view} が {company} であなたの音声を字幕にすることを求めています。字幕とマイクがオンの間、この通話での発言は {company} に送信されます。このコンピューターとサイトは音声を保存しません。',es:'{view} pide convertir tu voz en subtítulos con {company}. Mientras los subtítulos y tu micrófono estén activados, lo que digas en esta llamada se envía a {company}. Ni este equipo ni el sitio guardan el sonido.',fr:'Avec {company}, {view} demande à transformer votre voix en sous-titres. Tant que les sous-titres et votre micro sont activés, ce que vous dites dans cet appel est envoyé à {company}. Ni cet ordinateur ni le site ne gardent le son.'},
 noVoice:{en:'This device has no voice of its own for that language.','zh-Hant':'此裝置沒有該語言的內建語音。','zh-Hans':'此设备没有该语言的内置语音。',ja:'このデバイスにはその言語の内蔵音声がありません。',es:'Este dispositivo no tiene voz propia para ese idioma.',fr:'Cet appareil n’a pas de voix intégrée pour cette langue.'},
 saying:{en:'Already reading aloud.','zh-Hant':'正在朗讀中。','zh-Hans':'正在朗读中。',ja:'すでに読み上げ中です。',es:'Ya se está leyendo en voz alta.',fr:'Lecture déjà en cours.'},
 sayText:{en:'Give the text to read aloud: at most 1,000 characters.','zh-Hant':'請提供要朗讀的文字，最多 1,000 字。','zh-Hans':'请提供要朗读的文字，最多 1,000 字。',ja:'読み上げる文字を 1,000 文字以内で渡してください。',es:'Da el texto que leer en voz alta: como máximo 1.000 caracteres.',fr:'Donnez le texte à lire : 1 000 caractères au plus.'}};
export function callWord(word,locale,values={}){
 const code=String(locale||'en'),row=WORDS[word]||{en:word};
 const text=row[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||row.en;
 return text.replace(/\{(\w+)\}/g,(_,key)=>String(values[key]??''));
}
const plain=(value,limit)=>typeof value==='string'?value.replace(UNSAFE,' ').trim().slice(0,limit):'';
/** What a reviewed manifest lets a view do in calls (`spec.calls`, from `phemacast:calls`): the media servers it may join
 * (each a `wss://` origin, or `ws://` on this computer's own 127.0.0.1) and the kinds of media it may ask for. */
export function callDeclaration(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||value.version!=='1.0.0'||!Array.isArray(value.servers)||!Array.isArray(value.media))return null;
 const servers=value.servers.filter(item=>typeof item==='string').map(serverOrigin).filter(Boolean);
 const media=value.media.filter(item=>MEDIA.includes(item));
 return servers.length&&servers.length===value.servers.length&&media.length===value.media.length&&media.includes('microphone')?{servers,media}:null;
}
function serverOrigin(text){
 let url;try{url=new URL(text);}catch{return null;}
 if(url.username||url.password||url.search||url.hash||url.pathname!=='/'||text.length>200)return null;
 if(url.protocol==='wss:')return url.origin.replace(/^https:/,'wss:');
 if(url.protocol==='ws:'&&url.hostname==='127.0.0.1')return 'ws://'+url.host;
 return null;
}
/** A join the view asks for: a declared server, a ticket that looks like one, and what to turn on at once. */
export function callJoin(value,declaration,locale){
 if(!declaration)throw Error(callWord('undeclared',locale));
 const server=serverOrigin(typeof value?.server==='string'?value.server.replace(/\/$/,'')+'/':'');
 if(!server||!declaration.servers.includes(server))throw Error(callWord('server',locale));
 const ticket=typeof value?.ticket==='string'?value.ticket:'';
 if(!ticket||ticket.length>CALL_LIMITS.ticket||!/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(ticket))throw Error(callWord('ticket',locale));
 const wanted=MEDIA.filter(kind=>kind!=='screen'&&value?.[kind]===true);
 if(wanted.some(kind=>!declaration.media.includes(kind)))throw Error(callWord('media',locale));
 return {server,ticket,wanted};
}
/** A change the view asks for: media on or off, deafen, and each person's volume (0 to 1) by their key. */
export function callChange(value,declaration,locale){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>![...MEDIA,'deafen','volumes'].includes(key)))throw Error('Say which media to turn on or off.');
 const out={};
 for(const kind of [...MEDIA,'deafen'])if(Object.hasOwn(value,kind)){
  if(typeof value[kind]!=='boolean')throw Error('Say which media to turn on or off.');
  if(kind!=='deafen'&&value[kind]&&!declaration.media.includes(kind))throw Error(callWord('media',locale));
  out[kind]=value[kind];
 }
 if(Object.hasOwn(value,'volumes')){
  const volumes=value.volumes;
  if(!volumes||typeof volumes!=='object'||Array.isArray(volumes)||Object.keys(volumes).length>CALL_LIMITS.people||Object.entries(volumes).some(([key,level])=>key.length>CALL_LIMITS.key||!Number.isFinite(level)||level<0||level>1))throw Error('Give each volume from 0 to 1.');
  out.volumes={...volumes};
 }
 return out;
}
/** What the view asks of the call's pictures: which to turn on or off (`camera`, `screen`, `watch`) and, to turn one on,
 * their room's server and ticket. */
export function videoRequest(value,declaration,locale){
 const kinds=['camera','screen','watch'];
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['server','ticket',...kinds].includes(key))
  ||!kinds.some(kind=>Object.hasOwn(value,kind))||kinds.some(kind=>Object.hasOwn(value,kind)&&typeof value[kind]!=='boolean'))throw Error('Say which pictures to turn on or off.');
 const change=Object.fromEntries(kinds.filter(kind=>Object.hasOwn(value,kind)).map(kind=>[kind,value[kind]]));
 if(!kinds.some(kind=>change[kind]))return {change};
 if(['camera','screen'].some(kind=>change[kind]&&!declaration.media.includes(kind))||change.watch&&!declaration.media.some(kind=>kind!=='microphone'))throw Error(callWord('media',locale));
 const {server,ticket}=callJoin({server:value.server,ticket:value.ticket},declaration,locale);
 return {change,server,ticket};
}
/** What the view may ask of the cameras: open the container's own list, after the person's own press in the view. */
export function cameraRequest(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['open','pressed'].includes(key))||value.open!==true)throw Error('Say open: true to show the list of cameras.');
 return {open:true};
}
/** This device's cameras as the container lists them for the person: each one's id and name, in the device's order. A
 * camera with no name yet (before the person first allowed one) is numbered. Never sent to the view. */
export function cameraList(devices,locale){
 return (Array.isArray(devices)?devices:[]).filter(d=>d?.kind==='videoinput'&&typeof d.deviceId==='string'&&d.deviceId).slice(0,CALL_LIMITS.cameras)
  .map((d,i)=>({id:d.deviceId,name:plain(d.label,CALL_LIMITS.name)||callWord('cameraN',locale,{n:i+1})}));
}
// The camera the person chose, for the rest of this page's calls: kept nowhere else.
let chosenCamera='';
/** What the view may ask of the microphones and speakers: open the container's own list of one kind, after the person's
 * own press in the view. */
export function devicesRequest(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['open','kind','pressed'].includes(key))||value.open!==true||!['microphone','speaker'].includes(value.kind))
  throw Error('Say open: true and kind: microphone or speaker to show the list.');
 return {open:true,kind:value.kind};
}
// A browser's own entries that stand for another device: the system's default (Chrome, Edge) and Windows's
// communications device. The default is listed first under the system's name; the communications device is left out.
const STANDS_FOR=new Set(['default','communications']);
/** This device's microphones (`audioinput`) or speakers (`audiooutput`) as the container lists them for the person: the
 * system's default first where the browser names one, then each device by its name, in the device's order. A device with
 * no name yet (before the person first allowed the microphone) is numbered. Never sent to the view. */
export function deviceList(devices,kind,locale){
 const all=(Array.isArray(devices)?devices:[]).filter(d=>d?.kind===kind&&typeof d.deviceId==='string'&&d.deviceId&&d.deviceId.length<=CALL_LIMITS.deviceId);
 const fallback=kind==='audioinput'?'microphoneN':'speakerN',system=all.find(d=>d.deviceId==='default');
 const own=all.filter(d=>!STANDS_FOR.has(d.deviceId)).slice(0,CALL_LIMITS.devices).map((d,i)=>({id:d.deviceId,name:plain(d.label,CALL_LIMITS.name)||callWord(fallback,locale,{n:i+1})}));
 if(!system)return own;
 const named=plain(String(system.label||'').replace(/^Default\s*-\s*/i,''),CALL_LIMITS.name);
 return [{id:'default',name:named?callWord('systemDefaultOf',locale,{name:named}):callWord('systemDefault',locale),system:true},...own];
}
/** The system's own device in a list: its `default` entry, else the first, which Safari and Firefox list first. */
export const systemDevice=list=>(list.find(d=>d.system)||list[0])?.id||'';
/** How many devices of one kind the person may choose between: the system's default isn't one of its own. */
export const deviceCount=list=>list.filter(d=>!d.system).length;
const DEVICES_KEY='phemacast.call.devices';
const deviceId=value=>typeof value==='string'&&value&&value.length<=CALL_LIMITS.deviceId&&!/[\u0000-\u001f\u007f-\u009f]/.test(value)?value:'';
/** Where the chosen microphone and speaker are kept: only their ids, in this browser's own storage (AGENTS.md, Forum call
 * devices). A browser that refuses its storage keeps them for this page only. */
export function deviceKeep(storage=globalThis.localStorage){
 let page={microphone:'',speaker:''};
 const read=()=>{try{const kept=JSON.parse(storage?.getItem(DEVICES_KEY)||'null');return {microphone:deviceId(kept?.microphone),speaker:deviceId(kept?.speaker)};}catch{return {...page};}};
 return {read,write:change=>{const next={...read(),...Object.fromEntries(Object.entries(change).map(([key,value])=>[key,deviceId(value)]))};page=next;
  try{storage?.setItem(DEVICES_KEY,JSON.stringify(next));}catch{}}};
}
/** Whether this browser can send a call's voices to a chosen speaker. Safari and its web views can't. */
export const canChooseSpeaker=()=>typeof globalThis.HTMLMediaElement==='function'&&'setSinkId' in globalThis.HTMLMediaElement.prototype;
/** A list of this device's cameras, in the container's own dialog: one is chosen at a time, and Done or Esc closes it. */
export function cameraPanel({locale,cameras,chosen,choose,onClose=()=>{},kept,forget}){
 return devicePanel({locale,kind:'camera',items:cameras,chosen,choose,onClose,kept,forget});
}
const PANELS={camera:{title:'chooseCamera',failed:'cameraFailed',none:'noCameras'},microphone:{title:'chooseMicrophone',failed:'deviceFailed',none:'noMicrophones'},
 speaker:{title:'chooseSpeaker',failed:'deviceFailed',none:'noSpeakers'}};
/** A list of this device's cameras, microphones or speakers, in the container's own dialog: one is chosen at a time, and
 * Done or Esc closes it. `kept()` says whether this device keeps an Allow for calls here; `forget()` takes it back. */
export function devicePanel({locale,kind,items,chosen,choose,onClose=()=>{},kept=()=>false,forget=null}){
 const words=PANELS[kind];
 const dialog=document.createElement('dialog');dialog.className='pc-call-'+kind;dialog.setAttribute('aria-label',callWord(words.title,locale));
 const css=(node,style)=>{Object.assign(node.style,style);return node;};
 css(dialog,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',padding:'10px 12px',
  width:'min(340px,92vw)',maxHeight:'80vh',overflow:'auto',boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
 const head=css(document.createElement('h3'),{margin:'0 0 8px',font:'600 14px system-ui,sans-serif'});head.textContent=callWord(words.title,locale);
 const note=css(document.createElement('p'),{margin:'0 0 6px',color:'#b3261e'});note.setAttribute('role','status');
 const list=css(document.createElement('div'),{display:'grid',gap:'2px'});list.setAttribute('role','radiogroup');list.setAttribute('aria-label',callWord(words.title,locale));
 const done=document.createElement('button');done.type='button';done.textContent=callWord('cameraDone',locale);
 css(done,{font:'inherit',fontWeight:'600',padding:'3px 14px',borderRadius:'6px',cursor:'pointer'});
 const foot=css(document.createElement('div'),{display:'flex',justifyContent:'flex-end',alignItems:'center',gap:'8px',marginTop:'8px'});
 // Take back the Allow this device keeps: each call after asks again. Shown only while one is kept.
 const back=document.createElement('button');back.type='button';back.className='pc-call-forget';back.textContent=callWord('forget',locale);
 css(back,{font:'inherit',padding:'3px 10px',borderRadius:'6px',cursor:'pointer',marginRight:'auto'});back.hidden=!(forget&&kept());
 const told=css(document.createElement('span'),{marginRight:'auto',color:'GrayText'});told.setAttribute('role','status');told.hidden=true;
 back.onclick=()=>{forget();back.hidden=true;told.hidden=false;told.textContent=callWord('forgotten',locale);done.focus();};
 foot.append(back,told,done);
 let closed=false,busy=false;
 const close=()=>{if(closed)return;closed=true;if(dialog.open)dialog.close();dialog.remove();onClose();};
 done.onclick=close;dialog.oncancel=event=>{event.preventDefault();close();};
 function refresh(){
  if(closed)return;const all=items(),now=chosen();
  list.replaceChildren(...all.map(camera=>{
   const row=css(document.createElement('label'),{display:'flex',gap:'8px',alignItems:'center',padding:'5px 6px',borderRadius:'6px',cursor:'pointer',
    background:camera.id===now?'rgba(47,111,223,.14)':'transparent'});
   const pick=document.createElement('input');pick.type='radio';pick.name='pc-call-'+kind;pick.value=camera.id;pick.checked=camera.id===now;pick.disabled=busy;
   const name=css(document.createElement('span'),{overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'});name.textContent=camera.name;
   pick.onchange=async()=>{if(!pick.checked)return;busy=true;note.textContent='';refresh();
    try{await choose(camera.id);}catch{note.textContent=callWord(words.failed,locale);}busy=false;refresh();};
   row.append(pick,name);return row;}));
  if(!all.length)list.textContent=callWord(words.none,locale);
 }
 dialog.append(head,note,list,foot);document.body.append(dialog);refresh();dialog.showModal();
 (list.querySelector('input:checked')||done).focus();
 return {refresh,close,dialog};
}
/** A listen the view asks for: on or off, and the language spoken as Local Voice takes it (`auto`, `zh-TW` or `en`). */
export function listenRequest(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||typeof value.on!=='boolean')throw Error('Say whether to listen: on true or false.');
 return {on:value.on,language:speechLanguage(value.language)};
}
export function speechLanguage(code){
 const text=typeof code==='string'?code:'';
 return /^zh(?:$|[-_](?:hant|tw|hk|mo))/i.test(text)?'zh-TW':/^en(?:$|[-_])/i.test(text)?'en':'auto';
}
/** A text the view asks to have read aloud, or {stop: true}. */
export function sayRequest(value,locale){
 if(value?.stop===true)return {stop:true};
 const text=typeof value?.text==='string'?value.text.replace(UNSAFE,' ').replace(/\s+/g,' ').trim():'';
 if(!text||text.length>CALL_LIMITS.say)throw Error(callWord('sayText',locale));
 const lang=typeof value?.lang==='string'&&/^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8}){0,3}$/.test(value.lang)?value.lang.replace(/_/g,'-'):'';
 return {text,lang};
}
/** Apple devices list joke voices (Albert, Bells) and robotic ones (Eddy, Fred) among the plain ones, the first of them on
 * top: 2 for a joke voice, 1 for a robotic one, 0 for a plain one, -1 for one the person downloaded for its quality. */
const JOKES=/^(?:Albert|Bad News|Bahh|Bells|Boing|Bubbles|Cellos|Deranged|Good News|Hysterical|Jester|Organ|Pipe Organ|Superstar|Trinoids|Whisper|Wobble|Zarvox)(?=$| \()/;
const ROBOTS=/^(?:Eddy|Flo|Fred|Grandma|Grandpa|Junior|Kathy|Ralph|Reed|Rocko|Sandy|Shelley)(?=$| \()/;
const voiceRank=voice=>{const name=String(voice.name||'');return JOKES.test(name)?2:ROBOTS.test(name)?1:/\((?:Enhanced|Premium)\)/.test(name)?-1:0;};
/** This device's own voice for a language (`localService`, never a network voice): the exact language, else one of its
 * family (Traditional Chinese for zh-TW, zh-HK and zh-Hant; Simplified for the rest), else none. Of those that fit, the
 * plainest (`voiceRank`), then the device's default. English with no region is read as in the United States. */
export function localVoice(voices,lang){
 const own=[...(voices||[])].filter(voice=>voice&&voice.localService===true&&typeof voice.lang==='string');
 const tag=value=>String(value||'').toLowerCase().replace(/_/g,'-');
 const asked=tag(lang),code=asked==='en'?'en-us':asked;if(!code)return own.find(voice=>voice.default)||null;
 const family=value=>{const t=tag(value),base=t.split('-')[0];
  return base!=='zh'?base:/(hant|tw|hk|mo)/.test(t)?'zh-hant':'zh-hans';};
 // A joke voice comes last of all; else the exact language comes before a plainer voice of another region.
 const order=voice=>{const rank=voiceRank(voice);return (rank===2?100:0)+(tag(voice.lang)===code?0:10)+rank*2+(voice.default?0:1);};
 return own.filter(voice=>family(voice.lang)===family(code)).sort((one,other)=>order(one)-order(other))[0]||null;
}
const base64=bytes=>{let text='';for(let i=0;i<bytes.length;i+=0x8000)text+=String.fromCharCode(...bytes.subarray(i,i+0x8000));return btoa(text);};
/** Where the view marked its tiles, as the confined frame measured it: a box in the frame's own viewport, clamped to the
 * part of the frame that shows; null when there is none or it is too small for a tile. */
export function surfaceBox(value,frame){
 if(!value?.rect)return null;
 const {x,y,width,height}=value.rect;
 if(![x,y,width,height].every(Number.isFinite))return null;
 const left=Math.max(0,x),top=Math.max(0,y),right=Math.min(frame.width,x+width),bottom=Math.min(frame.height,y+height);
 if(right-left<CALL_LIMITS.minTile.width||bottom-top<CALL_LIMITS.minTile.height)return null;
 return {x:Math.round(left),y:Math.round(top),width:Math.round(right-left),height:Math.round(bottom-top)};
}
/** The places the view marked for single pictures, as the confined frame measured them: whose picture (`key`, `what`), its
 * whole box in the frame's viewport and the part of it that shows. */
export function pictureBoxes(values,frame){
 const number=rect=>rect&&typeof rect==='object'&&[rect.x,rect.y,rect.width,rect.height].every(Number.isFinite);
 return (Array.isArray(values)?values:[]).slice(0,CALL_LIMITS.tiles).flatMap(value=>{
  const {key,what,rect,part}=value||{};
  if(typeof key!=='string'||!key||key.length>CALL_LIMITS.key||!['camera','screen'].includes(what)||!number(rect)||!number(part))return [];
  const left=Math.max(0,rect.x,part.x),top=Math.max(0,rect.y,part.y),right=Math.min(frame.width,rect.x+rect.width,part.x+part.width),bottom=Math.min(frame.height,rect.y+rect.height,part.y+part.height);
  if(right-left<CALL_LIMITS.minPicture.width||bottom-top<CALL_LIMITS.minPicture.height)return [];
  return [{key,what,x:rect.x,y:rect.y,width:rect.width,height:rect.height,cut:[top-rect.y,rect.x+rect.width-right,rect.y+rect.height-bottom,left-rect.x]}];
 });
}
// The room a ticket is for, as the media server reads it; the server checks the ticket itself.
const roomOf=ticket=>{try{return String(JSON.parse(atob(ticket.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))).video?.room||'');}catch{return '';}};
// The camera and microphone a person allowed, which a container may keep for its site and account on this device
// (`allowKeep`: {read() -> {host: kinds}, write({host: kinds})}). Only an Allow is kept, never a refusal; a screen share
// and captions are never kept, so they ask every time. `listen` is joining the call at all.
const KEPT=['listen','microphone','camera'];
export function keptAllows(value){
 const kept={};
 if(!value||typeof value!=='object'||Array.isArray(value))return kept;
 for(const [host,kinds] of Object.entries(value).slice(0,CALL_LIMITS.allowHosts)){
  if(!/^[A-Za-z0-9.-]{1,253}(?::\d{1,5})?$/.test(host)||!Array.isArray(kinds))continue;
  const allowed=KEPT.filter(kind=>kinds.includes(kind));if(allowed.length)kept[host]=allowed;
 }
 return kept;
}
/** The container's own card: the person allows or refuses before any media turns on. Answers true or false. With
 * `keeps`, the container keeps an Allow on this device, and the card says so. */
export function consentCard({view,host,media,locale,company='',keeps=false}){
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='pc-call-consent';
  const kinds=media.length?media.map(kind=>callWord(kind,locale)).join(callWord('and',locale)):callWord('listen',locale);
  const text=document.createElement('p');text.textContent=company?callWord('captionsAsk',locale,{view:plain(view,120)||'—',company}):callWord('ask',locale,{view:plain(view,120)||'—',media:kinds,host});
  const yes=document.createElement('button'),no=document.createElement('button');yes.type=no.type='button';
  yes.textContent=callWord('allow',locale);no.textContent=callWord('deny',locale);
  // Its own compact look, in the page's light or dark scheme (system colours): no host stylesheet is assumed.
  Object.assign(dialog.style,{font:'13px system-ui,sans-serif',color:'CanvasText',background:'Canvas',border:'1px solid GrayText',borderRadius:'8px',
   padding:'12px 14px',maxWidth:'min(420px,90vw)',boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
  Object.assign(text.style,{margin:'0 0 10px',lineHeight:'1.4'});
  const kept=document.createElement('p');kept.className='pc-call-kept';kept.textContent=callWord('kept',locale);
  Object.assign(kept.style,{margin:'-4px 0 10px',lineHeight:'1.4',fontSize:'12px',color:'GrayText'});
  kept.hidden=!(keeps&&!company&&(!media.length||media.some(kind=>kind!=='screen')));
  const row=document.createElement('div');Object.assign(row.style,{display:'flex',justifyContent:'flex-end',gap:'8px'});
  for(const button of [no,yes])Object.assign(button.style,{font:'inherit',padding:'3px 12px',borderRadius:'6px',cursor:'pointer'});
  yes.style.fontWeight='600';row.append(no,yes);
  let timer=null;
  const done=value=>{if(!dialog.isConnected)return;clearTimeout(timer);dialog.close();dialog.remove();resolve(value);};
  timer=setTimeout(()=>done(false),CALL_LIMITS.consentMs);
  yes.onclick=()=>done(true);no.onclick=()=>done(false);dialog.oncancel=event=>{event.preventDefault();done(false);};
  dialog.append(text,kept,row);document.body.append(dialog);dialog.showModal();no.focus();
 });
}
/** One of the release's pictures (an SVG), drawn once at 1280×720 into a JPEG, which every browser's processor reads. */
async function drawnPicture(url){
 const image=new Image();image.src=url;await image.decode();
 const canvas=document.createElement('canvas');canvas.width=1280;canvas.height=720;canvas.getContext('2d').drawImage(image,0,0,1280,720);
 return canvas.toDataURL('image/jpeg',0.9);
}
let active=null;
/** The call of one view. `client()` loads the media client; `consent(request)` asks the person. */
export class CallSession {
 // `speech`: the container's speech-to-text adapter ({transcribe({audio, mediaType, language}) -> {text}}), or none;
 // `synth`, `Recorder` and `Utterance`: the page's own speech and recording (replaced in tests).
 // `through`: hands one sentence of captions to the view's own agent ({reference, input}) and answers its result, or none.
 constructor({root,frame,client,consent=consentCard,locale=()=>'en',title=()=>'',onState=()=>{},speech=null,through=null,meter=loudness,
  synth=globalThis.speechSynthesis,Recorder=globalThis.MediaRecorder,Utterance=globalThis.SpeechSynthesisUtterance,effects=null,devicesKeep=null,allowKeep=null}){
  this.root=root;this.frame=frame;this.client=client;this.consent=consent;
  // `allowKeep`: the container's keep of this site's account's Allow on this device (keptAllows); none, and every call asks.
  this.allowKeep=typeof allowKeep?.read==='function'&&typeof allowKeep?.write==='function'?allowKeep:null;this.locale=locale;this.title=title;this.onState=onState;
  this.speech=speech;this.through=through;this.meter=meter;this.captions=null;this.agreed=new Set();this.synth=synth;this.Recorder=Recorder;this.Utterance=Utterance;this.listening=null;this.reading=null;
  // Background and noise: `effects` is the container's {loader(), base, keep?}; none, and the call has no effects.
  this.fx={adapter:effects?.loader&&effects?.base?effects:null,keep:effects?.keep||browserKeep(),kept:null,module:null,loading:0,can:null,off:'',
   video:null,audio:null,context:null,paused:false,slowness:new Slowness(),panel:null,preview:null,images:new Map(),noiseTurn:0,noiseOff:false,since:0};
  this.room=null;this.at='';this.status='idle';this.reason=null;this.allowed=new Set();this.deafened=false;this.volumes=new Map();this.box=null;this.boxes=null;this.pictures=null;this.picturing=Promise.resolve();this.tiles=new Map();this.sounds=new Map();this.timer=null;
  this.cameraList=[];this.cameraMenu=null;this.onDevices=null;
  // Microphones and speakers: this device's lists, the one menu open, the speaker the voices play on, and what was taken away.
  this.inputs=[];this.outputs=[];this.deviceMenu=null;this.speakerId='';this.speakerKept=false;this.unplugged=new Set();this.devicesKeep=devicesKeep||deviceKeep();
 }
 static get active(){return active;}
 /** The kinds this device kept an Allow for at one media server. */
 keptAt(host){if(!this.allowKeep)return new Set();try{return new Set(keptAllows(this.allowKeep.read())[host]||[]);}catch{return new Set();}}
 hasKept(){if(!this.allowKeep)return false;try{return Object.keys(keptAllows(this.allowKeep.read())).length>0;}catch{return false;}}
 /** Keep an Allow the person just gave, beside what was kept. A screen share is never kept. */
 keepAllow(host,kinds){
  if(!this.allowKeep||!kinds.some(kind=>KEPT.includes(kind)))return;
  try{
   const all=keptAllows(this.allowKeep.read()),now=new Set([...(all[host]||[]),...kinds]);
   if(!all[host]&&Object.keys(all).length>=CALL_LIMITS.allowHosts)return;
   this.allowKeep.write({...all,[host]:KEPT.filter(kind=>now.has(kind))});
  }catch{}
 }
 /** Take back every Allow kept for this site's account: each call after asks again. What is on in this call stays on. */
 forgetAllows(){if(this.allowKeep)try{this.allowKeep.write({});}catch{}}
 /** Join a room: ask the person, connect, then turn on what they allowed. Answers the call's state. In a call already,
  * another room is a move: the person stays where they are until the card, if one is needed, is answered. */
 async join(value,declaration){
  const locale=this.locale(),{server,ticket,wanted}=callJoin(value,declaration,locale);
  if(active&&active!==this)throw Error(callWord('busy',locale));
  const host=new URL(server.replace(/^ws/,'http')).host,at=roomOf(ticket),from=this.status==='joined'&&at!==this.at?this.room:null;
  if(this.room&&!from)return this.state();
  // Asked unless this call already had this media server, or this device kept an Allow for it, and each medium wanted was allowed.
  const kept=this.keptAt(host),known=!!from&&host===this.host;
  const asking=wanted.filter(kind=>!(known&&this.allowed.has(kind))&&!kept.has(kind)),asked=!known&&!kept.has('listen')||asking.length>0;
  if(asked&&!await this.consent({view:this.title(),host,media:asking,locale,keeps:!!this.allowKeep}))throw Error(callWord('declined',locale));
  if(asked)this.keepAllow(host,['listen',...asking]);
  // While the card was open the call may have ended, or another press may have joined: that one stands.
  if(this.room!==from){if(this.room)return this.state();throw Error(callWord('failed',locale));}
  if(from){this.status='joining';this.clear();this.agreed.clear();if(!known)this.allowed.clear();}
  wanted.forEach(kind=>this.allowed.add(kind));kept.forEach(kind=>kind!=='listen'&&this.allowed.add(kind));this.host=host;this.at=at;
  active=this;this.status='joining';this.emit();
  // Noise removal's audio context is made here, within the person's click, so the page lets it run.
  if(wanted.includes('microphone'))this.audioContext();
  try{
   const client=await this.client();
   if(!client?.Room)throw Error(callWord('unavailable',locale));
   // The microphone kept on this device, where it is still here; else the system's own.
   const microphone=this.devicesKeep.read().microphone;
   const room=new client.Room({adaptiveStream:true,dynacast:true,...(microphone?{audioCaptureDefaults:{deviceId:{ideal:microphone}}}:{})});this.room=room;this.events=client.RoomEvent;this.Track=client.Track;
   for(const name of Object.values(client.RoomEvent))room.on(name,()=>this.changed());
   room.on(client.RoomEvent.TrackSubscribed,(track,publication,participant)=>this.attach(track,participant));
   room.on(client.RoomEvent.TrackUnsubscribed,track=>this.detach(track));
   // A drop after joining ends the call; a failure while joining is the join's own error; a room moved from is over.
   room.on(client.RoomEvent.Disconnected,()=>{if(this.room===room&&this.status==='joined')this.ended('left');});
   const started=performance.now();
   await room.connect(server,ticket,{autoSubscribe:true});
   this.watchCameras();
   // Joined once what the person allowed is on, so the view never hears a half-made call.
   for(const kind of wanted)await this.turn(kind,true);
   this.joinMs=Math.round(performance.now()-started);
   this.status='joined';this.bar();this.emit();return this.state();
  }catch(error){
   const reason=error?.name==='NotAllowedError'?callWord('blocked',locale):String(error?.message||'')||callWord('failed',locale);
   this.ended('failed');throw Error(reason);
  }
 }
 /** Turn media on or off, deafen, or set people's volumes. Turning media on that the person hasn't allowed asks again. */
 async set(value,declaration){
  const locale=this.locale(),change=callChange(value,declaration,locale);
  if(!this.room)throw Error(callWord('none',locale));
  // A screen share asks every time, so the screen is chosen right after the person's own click in the container's page.
  const kept=this.keptAt(this.host),asking=MEDIA.filter(kind=>change[kind]===true&&(kind==='screen'||!this.allowed.has(kind)&&!kept.has(kind)));
  if(asking.length){if(!await this.consent({view:this.title(),host:this.host,media:asking,locale,keeps:!!this.allowKeep}))throw Error(callWord('declined',locale));asking.forEach(kind=>kind!=='screen'&&this.allowed.add(kind));this.keepAllow(this.host,asking);}
  kept.forEach(kind=>change[kind]===true&&kind!=='listen'&&this.allowed.add(kind));
  for(const kind of MEDIA)if(Object.hasOwn(change,kind))await this.turn(kind,change[kind]);
  if(Object.hasOwn(change,'deafen')){this.deafened=change.deafen;if(this.deafened)this.hush();}
  for(const [key,level] of Object.entries(change.volumes||{}))this.volumes.set(key,level);
  this.levels();this.changed();return this.state();
 }
 async turn(kind,on){
  const me=this.room.localParticipant;
  try{
   // Noise removal follows without holding the call: until it runs, the microphone is sent as it is.
   if(kind==='microphone'){await me.setMicrophoneEnabled(on);if(on){this.withNoise();this.findCameras();}}
   // A camera with a chosen background gets it before it is sent, as in the pictures' room (take).
   else if(kind==='camera'&&on&&this.fx.adapter&&this.kept().choice.background!=='none'&&!this.cameraTrack()){
    const track=await this.take('camera');
    try{await me.publishTrack(track,{source:this.Track.Source.Camera});}catch(error){track.stop();throw error;}
   }
   else if(kind==='camera'){await me.setCameraEnabled(on,on?this.cameraCapture().video:undefined);if(on)this.findCameras();}
   else await me.setScreenShareEnabled(on,{audio:false});
  }catch(error){if(error?.name==='NotAllowedError')throw Error(callWord('blocked',this.locale()));throw error;}
 }
 /** The call's pictures, in their own room (the head of this file): what the person shows there and whether they watch. */
 async video(value,declaration){
  const locale=this.locale(),{change,server,ticket}=videoRequest(value,declaration,locale);
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  // Turning a picture off names no media server: there is nothing to ask or keep then.
  const pictures=server?new URL(server.replace(/^ws/,'http')).host:'',kept=this.keptAt(pictures);
  const wanted=['camera','screen'].filter(kind=>change[kind]&&!this.sent(kind)),asking=wanted.filter(kind=>kind==='screen'||!this.allowed.has(kind)&&!kept.has(kind));
  if(asking.length&&!await this.consent({view:this.title(),host:pictures,media:asking,locale,keeps:!!this.allowKeep}))throw Error(callWord('declined',locale));
  if(asking.includes('camera')&&pictures)this.keepAllow(pictures,['camera']);
  if(asking.includes('camera')||wanted.includes('camera')&&kept.has('camera'))this.allowed.add('camera');
  const taken=[],room=this.room;
  try{
   // Taken right after the person's own click, before anything else is waited for: a browser asks for that.
   for(const kind of wanted)taken.push({kind,track:await this.take(kind)});
   // One change at a time: each starts from what the last one left.
   // A picture asked for in one room never opens after the call has moved to another.
   const work=this.picturing.then(()=>{if(this.room!==room)throw Error(callWord('none',locale));return this.picture(change,server,ticket,taken);});this.picturing=work.catch(()=>{});await work;
  }catch(error){
   for(const {kind,track} of taken)if(this.sent(kind)?.track!==track)track.stop();
   if(this.pictures&&!this.wants())this.closePictures();
   this.changed();throw error?.name==='NotAllowedError'?Error(callWord('blocked',locale)):Error(String(error?.message||'')||callWord('failed',locale));
  }
  this.changed();return this.state();
 }
 async take(kind){
  const me=this.room?.localParticipant;if(!me)throw Error(callWord('none',this.locale()));
  const [track]=await (kind==='camera'?me.createTracks(this.cameraCapture()):me.createScreenTracks(SENDS.screen.capture));
  if(!track)throw Error(callWord('failed',this.locale()));
  if(kind==='camera'){await this.withBackground(track);this.findCameras();}
  return track;
 }
 sent(kind){return this.pictures?.room.localParticipant?.getTrackPublication?.(this.Track.Source[SENDS[kind].source])||null;}
 // Whether the pictures' room is still needed: the person shows something there, or watches.
 wants(){return !!this.pictures&&(this.pictures.watch||!!this.sent('camera')||!!this.sent('screen'));}
 async picture(change,server,ticket,taken){
  for(const kind of ['camera','screen'])if(change[kind]===false){const track=this.sent(kind)?.track;if(track)await this.pictures.room.localParticipant.unpublishTrack(track,true);}
  if(change.camera||change.screen||change.watch){
   if(!this.room)throw Error(callWord('none',this.locale()));
   if(!this.pictures)await this.openPictures(server,ticket);
  }
  if(!this.pictures)return;
  if(Object.hasOwn(change,'watch')){this.pictures.watch=change.watch;this.watch();}
  for(const {kind,track} of taken)await this.send(kind,track);
  if(!this.wants())this.closePictures();
 }
 async openPictures(server,ticket){
  const client=await this.client(),{RoomEvent}=client,room=new client.Room({adaptiveStream:true,dynacast:true}),pictures={room,watch:false};this.dropped=false;
  const watch=()=>{if(this.pictures===pictures)this.watch();};
  for(const name of Object.values(RoomEvent))room.on(name,()=>this.changed());
  for(const name of [RoomEvent.TrackPublished,RoomEvent.ParticipantConnected,RoomEvent.ParticipantPermissionsChanged])room.on(name,watch);
  // What the browser's own control stopped, or the media server took away, is over; with nothing left the room closes.
  room.on(RoomEvent.LocalTrackUnpublished,()=>this.picturing=this.picturing.then(()=>{if(this.pictures===pictures&&!this.wants())this.closePictures();}));
  room.on(RoomEvent.Disconnected,()=>{if(this.pictures===pictures){this.closePictures();this.dropped=true;this.changed();}});
  // Whether the pictures are in view changes with the page's own visibility too.
  pictures.look=()=>this.changed();document.addEventListener('visibilitychange',pictures.look);this.pictures=pictures;
  try{await within(room.connect(server,ticket,{autoSubscribe:false}),CALL_LIMITS.connectMs,callWord('slowVideo',this.locale()));}
  catch(error){if(this.pictures===pictures)this.closePictures();this.dropped=false;throw error;}
  if(this.pictures!==pictures)throw Error(callWord('none',this.locale()));
 }
 async send(kind,track){
  const me=this.pictures.room.localParticipant,source=this.Track.Source[SENDS[kind].source],until=performance.now()+CALL_LIMITS.publishMs;
  // The person's place to show reaches a room they are already in a moment after the view was told of it.
  // A send the media server never answers ends at the limit; if it is published after all, it is taken back.
  const late=()=>me.unpublishTrack(track,true).catch(()=>{});
  for(;;)try{await within(me.publishTrack(track,{source,...SENDS[kind].publish}),CALL_LIMITS.sendMs,callWord('slowVideo',this.locale()),late);return;}
  catch(error){if(error?.status!==403||performance.now()>until||!this.pictures)throw error;await new Promise(resolve=>setTimeout(resolve,200));}
 }
 // Ask for everyone's pictures while the person watches, and for none otherwise.
 watch(){
  const {room,watch}=this.pictures;
  for(const p of room.remoteParticipants.values())for(const publication of p.trackPublications.values())
   if(publication.kind==='video'&&(publication.isDesired!==watch||watch&&!publication.isSubscribed&&publication.permissionStatus==='not_allowed'))publication.setSubscribed(watch);
 }
 closePictures(){const pictures=this.pictures;if(!pictures)return;this.pictures=null;document.removeEventListener('visibilitychange',pictures.look);pictures.room.disconnect().catch(()=>{});}
 /** Where the view's tiles go: one box for them all (the frame's measure, `surfaceBox`) or one for each picture
  * (`pictureBoxes`); none takes them away. */
 place(value){
  const frame=this.frame;if(!frame)return;const before=!!this.boxes?.length;
  const size={width:frame.clientWidth,height:frame.clientHeight};
  this.boxes=Array.isArray(value?.pictures)?pictureBoxes(value.pictures,size):null;
  this.box=this.boxes?null:surfaceBox(value,size);this.draw();if(before!==!!this.boxes?.length)this.changed();
 }
 /** Listen to the person, or stop and answer what they said. Only while they are in the call with their microphone on. */
 async listen(value){
  const locale=this.locale(),{on,language}=listenRequest(value);
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  if(!on)return this.heard();
  if(this.listening)return {listening:true};
  if(typeof this.speech?.transcribe!=='function')throw Error(callWord('noSpeech',locale));
  const me=this.room.localParticipant;
  const publication=[...me.trackPublications.values()].find(p=>p.kind==='audio'&&p.source===this.Track?.Source?.Microphone);
  const track=publication?.track?.mediaStreamTrack;
  if(!this.allowed.has('microphone')||!me.isMicrophoneEnabled||!track||track.readyState!=='live'||typeof this.Recorder!=='function')throw Error(callWord('micOff',locale));
  // Its own copy of the microphone: the room keeps hearing the person, and stopping the copy leaves the call's track on.
  const copy=track.clone(),recorder=new this.Recorder(new MediaStream([copy])),chunks=[];
  const listening={recorder,copy,chunks,language,size:0,stopped:null,timer:null,hold:null};
  listening.stopped=new Promise(resolve=>{recorder.onstop=resolve;recorder.onerror=resolve;});
  recorder.ondataavailable=event=>{if(!event.data?.size)return;listening.size+=event.data.size;
   if(listening.size>CALL_LIMITS.clipBytes){listening.tooLarge=true;this.stopRecording(listening);}else chunks.push(event.data);};
  recorder.start(1000);this.listening=listening;
  // At 30 seconds it stops by itself; a clip nobody asks for within 10 seconds more is dropped.
  listening.timer=setTimeout(()=>{this.stopRecording(listening);listening.hold=setTimeout(()=>{if(this.listening===listening)this.dropListening();},CALL_LIMITS.clipHoldMs);},CALL_LIMITS.listenMs);
  this.bar();this.emit();return {listening:true};
 }
 stopRecording(listening){clearTimeout(listening.timer);if(listening.recorder.state!=='inactive'){try{listening.recorder.stop();}catch{}}listening.copy.stop();}
 dropListening(){const listening=this.listening;if(!listening)return;this.listening=null;this.stopRecording(listening);clearTimeout(listening.hold);listening.chunks.length=0;this.bar();this.emit();}
 async heard(){
  const locale=this.locale(),listening=this.listening;
  if(!listening)throw Error(callWord('notListening',locale));
  this.stopRecording(listening);await listening.stopped;clearTimeout(listening.hold);
  this.listening=null;this.bar();this.emit();
  if(listening.tooLarge)throw Error(callWord('clipLarge',locale));
  const clip=new Blob(listening.chunks,{type:listening.recorder.mimeType||'audio/webm'});listening.chunks.length=0;
  if(!clip.size)return {text:''};
  const audio=base64(new Uint8Array(await clip.arrayBuffer()));
  let timer=null;
  const late=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(callWord('slow',locale))),CALL_LIMITS.transcribeMs);});
  try{
   const answer=await Promise.race([this.speech.transcribe({audio,mediaType:(clip.type||'audio/webm').split(';')[0],language:listening.language}),late]);
   return {text:plain(typeof answer?.text==='string'?answer.text:'',CALL_LIMITS.text)};
  }finally{clearTimeout(timer);}
 }
 /** Captions that keep listening (captions.mjs). Turning them on follows the person's own press; while they are on the
  * view may change who agreed, the language or `wait` without one, never where a sentence goes. A company is asked about once in each room. */
 async caption(value,pressed){
  const locale=this.locale(),request=captionRequest(value);
  if(!request.on){this.dropCaptions();return this.captionState();}
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  const same=this.captions&&this.captions.company===request.company&&JSON.stringify(this.captions.through)===JSON.stringify(request.through);
  if(same){Object.assign(this.captions,{wait:request.wait,language:request.language,with:request.with});this.bar();this.emit();return this.captionState();}
  if(!pressed)throw Error('Turn on captions from your own press in the view.');
  if(!this.canCaption(!!request.through))throw Error(callWord('captionsOff',locale));
  if(!this.microphone())throw Error(callWord('captionsMic',locale));
  const room=this.room;
  if(request.through&&!this.agreed.has(request.company)){
   if(!await this.consent({view:this.title(),host:this.host,media:[],locale,company:request.company}))throw Error(callWord('declined',locale));
   if(this.room!==room)throw Error(callWord('none',locale));
   this.agreed.add(request.company);
  }
  this.dropCaptions();
  this.captions={...request,said:0,lines:[],waiting:[],busy:false,failures:0,error:'',cutter:null,copy:null,meter:null,source:null};
  this.bar();this.emit();this.followMicrophone();return this.captionState();
 }
 canCaption(through){return typeof this.Recorder==='function'&&typeof (through?this.through:this.speech?.transcribe)==='function';}
 // The person's own microphone track in the call, only while it is on.
 microphone(){
  const me=this.room?.localParticipant;if(!me||!this.allowed.has('microphone')||!me.isMicrophoneEnabled)return null;
  const track=[...me.trackPublications.values()].find(p=>p.kind==='audio'&&p.source===this.Track?.Source?.Microphone)?.track?.mediaStreamTrack;
  return track?.readyState==='live'?track:null;
 }
 // Captions follow the microphone the call uses: none while it is muted, and the new one after it changes.
 followMicrophone(){
  const captions=this.captions;if(!captions)return;
  const source=this.microphone();if(source===captions.source)return;
  this.dropCutter(captions);captions.source=source;if(!source)return;
  const copy=source.clone(),meter=this.meter(copy);captions.copy=copy;captions.meter=meter;
  const speaking=()=>(this.room?.activeSpeakers||[]).map(p=>p.identity).filter(key=>key!==this.room.localParticipant.identity);
  captions.cutter=new Sentences({track:copy,Recorder:this.Recorder,level:()=>meter.level(),speaking,
   off:()=>captions.wait||!!this.listening||!!this.reading,others:()=>speaking().some(key=>!captions.with.has(key)),
   piece:clip=>{captions.waiting.push(clip);while(captions.waiting.length>CAPTION_LIMITS.queue)captions.waiting.shift();this.nextCaption(captions);}});
 }
 dropCutter(captions){captions.cutter?.stop();captions.copy?.stop();captions.meter?.close();captions.cutter=captions.copy=captions.meter=null;}
 dropCaptions(){const captions=this.captions;if(!captions)return;this.captions=null;captions.waiting.length=0;this.dropCutter(captions);this.bar();this.emit();}
 // One sentence at a time, in the order said. Three failures in a row turn captions off, and the state says why.
 async nextCaption(captions){
  if(captions.busy||this.captions!==captions)return;const clip=captions.waiting.shift();if(!clip)return;
  captions.busy=true;let timer=null;
  try{
   const audio=base64(new Uint8Array(await clip.blob.arrayBuffer())),mediaType=(clip.blob.type||'audio/webm').split(';')[0],language=captions.language;
   if(this.captions!==captions)return;
   const late=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(callWord('slow',this.locale()))),CAPTION_LIMITS.answerMs);});
   const asked=captions.through?this.through({reference:captions.through.reference,input:{...captions.through.input,
     parameters:{...captions.through.input.parameters,audio,media_type:mediaType,language,speaking:clip.speaking}}}):this.speech.transcribe({audio,mediaType,language});
   const answer=await Promise.race([asked,late]);
   if(this.captions!==captions)return;
   captions.failures=0;captions.error='';
   const text=plain(typeof answer?.text==='string'?answer.text:'',CALL_LIMITS.text),why=plain(answer?.why,40);
   if(text||why){captions.lines.push({n:++captions.said,text,...(why?{why}:{})});captions.lines.splice(0,captions.lines.length-CAPTION_LIMITS.lines);}
  }catch(error){
   if(this.captions!==captions)return;
   captions.error=plain(String(error?.message||''),300)||callWord('failed',this.locale());
   if(++captions.failures>=CAPTION_LIMITS.failures){const {error:reason}=captions;this.dropCaptions();this.captionsEnded=reason;}
  }finally{clearTimeout(timer);captions.busy=false;if(this.captions===captions||this.captionsEnded){this.emit();this.captionsEnded='';}if(this.captions===captions)this.nextCaption(captions);}
 }
 captionState(){
  const captions=this.captions;
  return {device:this.canCaption(false),service:this.canCaption(true),on:!!captions,wait:!!captions?.wait,hears:!!captions?.cutter&&!captions.wait,company:captions?.company||'',
   lines:captions?captions.lines.map(line=>({...line})):[],...(captions?.error||this.captionsEnded?{error:captions?.error||this.captionsEnded}:{})};
 }
 // --- cameras ---------------------------------------------------------------------------------------------------------
 /** How a camera is taken: the call's size, from the camera the person chose while it is still there. */
 cameraCapture(){
  const use=chosenCamera&&(!this.cameraList.length||this.cameraList.some(camera=>camera.id===chosenCamera))?chosenCamera:'';
  return {...SENDS.camera.capture,video:{...SENDS.camera.capture.video,...(use?{deviceId:{exact:use}}:{})}};
 }
 /** This device's cameras now. Their names come once the person has allowed a camera. */
 async findCameras(){
  let devices=[];try{devices=await globalThis.navigator?.mediaDevices?.enumerateDevices?.();}catch{}
  const locale=this.locale();this.cameraList=cameraList(devices,locale);
  this.inputs=deviceList(devices,'audioinput',locale);this.outputs=canChooseSpeaker()?deviceList(devices,'audiooutput',locale):[];
  await this.followDevices();
  this.cameraMenu?.refresh();this.deviceMenu?.refresh();this.emit();return this.cameraList;
 }
 // A camera plugged in or taken away (an iPhone coming near the Mac or leaving) changes the list at once.
 watchCameras(){
  const devices=globalThis.navigator?.mediaDevices;if(!devices?.addEventListener||this.onDevices)return void this.findCameras();
  this.onDevices=()=>this.findCameras();devices.addEventListener('devicechange',this.onDevices);this.findCameras();
 }
 unwatchCameras(){
  if(this.onDevices)globalThis.navigator?.mediaDevices?.removeEventListener?.('devicechange',this.onDevices);
  this.onDevices=null;this.cameraMenu?.close();this.cameraMenu=null;this.deviceMenu?.close();this.deviceMenu=null;
  this.speakerId='';this.speakerKept=false;this.unplugged.clear();
 }
 // The camera on now: the one its track was taken from, else the one chosen, else the device's first.
 cameraNow(){
  const track=this.cameraTrack(),id=track?.mediaStreamTrack?.getSettings?.().deviceId||'';
  return [id,chosenCamera].find(value=>value&&this.cameraList.some(camera=>camera.id===value))||this.cameraList[0]?.id||'';
 }
 /** Open the container's own list of cameras, after the person's own press in the view, while they are in the call. */
 async camera(value,pressed){
  const locale=this.locale();cameraRequest(value);
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  if(!pressed)throw Error('Open the list of cameras from your own press in the view.');
  if(!this.cameraMenu){
   this.deviceMenu?.close();
   this.cameraMenu=cameraPanel({locale,cameras:()=>this.cameraList,chosen:()=>this.cameraNow(),choose:id=>this.useCamera(id),onClose:()=>{this.cameraMenu=null;this.emit();},
    kept:()=>this.hasKept(),forget:()=>this.forgetAllows()});
   this.findCameras();
  }
  return {open:true,cameras:this.cameraList.length};
 }
 /** The person's choice: taken by the camera already on, in place, and by every camera turned on after in this page. */
 async useCamera(id){
  if(!this.cameraList.some(camera=>camera.id===id))throw Error(callWord('cameraFailed',this.locale()));
  const before=chosenCamera;chosenCamera=id;
  const track=this.cameraTrack();
  // LiveKit answers false when the track didn't move to that camera.
  try{const moved=track?.setDeviceId?await track.setDeviceId(id):track&&this.room?.switchActiveDevice?await this.room.switchActiveDevice('videoinput',id):true;
   if(moved===false)throw Error(callWord('cameraFailed',this.locale()));}
  catch(error){chosenCamera=before;throw error;}
  this.changed();
 }
 // --- microphones and speakers --------------------------------------------------------------------------------------
 micTrack(){return this.room?.localParticipant?.getTrackPublication?.(this.Track?.Source?.Microphone)?.track||null;}
 /** The microphone on now: the one its track was taken from, else the one the call would take, else the system's. */
 microphoneNow(){
  const listed=id=>id&&this.inputs.some(device=>device.id===id)?id:'';
  return listed(this.micTrack()?.mediaStreamTrack?.getSettings?.().deviceId)||listed(this.room?.getActiveDevice?.('audioinput'))
   ||listed(this.devicesKeep.read().microphone)||systemDevice(this.inputs);
 }
 speakerNow(){return this.speakerId&&this.outputs.some(device=>device.id===this.speakerId)?this.speakerId:systemDevice(this.outputs);}
 /** Follow what this device has now: the speaker kept on it, once the browser names its devices; and a microphone or
  * speaker taken away during the call gives way to the system's default, which the state says (`unplugged`). */
 async followDevices(){
  if(!this.room||this.status==='left'||this.status==='failed')return;
  const kept=this.devicesKeep.read();
  if(!this.speakerKept&&this.outputs.length){this.speakerKept=true;
   if(kept.speaker&&kept.speaker!==systemDevice(this.outputs)&&this.outputs.some(device=>device.id===kept.speaker))await this.moveSpeaker(kept.speaker).catch(()=>{});}
  const on=this.micTrack()?.mediaStreamTrack?.getSettings?.().deviceId||'';
  if(on&&this.inputs.length&&!STANDS_FOR.has(on)&&!this.inputs.some(device=>device.id===on)){
   this.unplugged.add('microphone');await this.moveMicrophone(systemDevice(this.inputs)).catch(()=>{});}
  if(this.speakerId&&this.outputs.length&&!this.outputs.some(device=>device.id===this.speakerId)){
   this.unplugged.add('speaker');await this.moveSpeaker(systemDevice(this.outputs)).catch(()=>{this.speakerId='';});}
 }
 /** The microphone the call sends, switched in place: its noise removal goes with it. Answers false when it didn't move. */
 async moveMicrophone(id){
  const room=this.room,track=this.micTrack();
  if(room?.switchActiveDevice)return room.switchActiveDevice('audioinput',id);
  return track?.setDeviceId?track.setDeviceId(id):true;
 }
 /** Every voice of the call on one speaker: the media client's, and each voice this page plays. */
 async moveSpeaker(id){
  if(this.room?.switchActiveDevice)await this.room.switchActiveDevice('audiooutput',id);
  await Promise.all([...this.sounds.values()].map(sound=>typeof sound.setSinkId==='function'?sound.setSinkId(id):null));
  this.speakerId=id;
 }
 /** Open the container's own list of microphones or speakers, after the person's own press in the view, in the call. */
 async devices(value,pressed){
  const locale=this.locale(),{kind}=devicesRequest(value);
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  if(!pressed)throw Error('Open the list of devices from your own press in the view.');
  if(kind==='speaker'&&!canChooseSpeaker())throw Error(callWord('noSpeakers',locale));
  if(this.deviceMenu?.kind!==kind){
   this.cameraMenu?.close();this.deviceMenu?.close();
   const microphone=kind==='microphone';
   const menu=devicePanel({locale,kind,items:()=>microphone?this.inputs:this.outputs,chosen:()=>microphone?this.microphoneNow():this.speakerNow(),
    choose:id=>microphone?this.useMicrophone(id):this.useSpeaker(id),onClose:()=>{if(this.deviceMenu===menu){this.deviceMenu=null;this.emit();}},
    ...(microphone?{kept:()=>this.hasKept(),forget:()=>this.forgetAllows()}:{})});
   menu.kind=kind;this.deviceMenu=menu;this.findCameras();
  }
  return {open:true,kind,count:deviceCount(kind==='microphone'?this.inputs:this.outputs)};
 }
 /** The person's microphone: taken at once by the call, and kept on this device for the calls after. */
 async useMicrophone(id){
  if(!this.inputs.some(device=>device.id===id))throw Error(callWord('deviceFailed',this.locale()));
  if(await this.moveMicrophone(id)===false)throw Error(callWord('deviceFailed',this.locale()));
  this.devicesKeep.write({microphone:id});this.unplugged.delete('microphone');this.changed();
 }
 /** The person's speaker: every voice of the call moves to it at once, and it is kept on this device for the calls after.
  * One that won't play keeps the one before. */
 async useSpeaker(id){
  if(!canChooseSpeaker()||!this.outputs.some(device=>device.id===id))throw Error(callWord('deviceFailed',this.locale()));
  const before=this.speakerNow();
  try{await this.moveSpeaker(id);}catch{await this.moveSpeaker(before).catch(()=>{});throw Error(callWord('deviceFailed',this.locale()));}
  this.devicesKeep.write({speaker:id});this.unplugged.delete('speaker');this.changed();
 }
 // --- background and noise (effects.mjs; call-effects.mjs does the work) -------------------------------------------
 /** What is kept on this device: the choice and the person's own picture, read once. */
 kept(){return this.fx.kept??=(kept=>({choice:effectsChoice(kept?.choice),picture:pictureData(kept?.picture)}))(this.fx.keep.read());}
 /** Open the container's own panel, after the person's own press in the view, while they are in the call. */
 async effects(value,pressed){
  const locale=this.locale();effectsRequest(value);
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  if(!this.fx.adapter)throw Error(effectWord('cantBackground',locale));
  if(!pressed)throw Error('Open the background and noise panel from your own press in the view.');
  if(!this.fx.panel){
   const fx=this.fx;
   fx.panel=effectsPanel({locale,base:fx.adapter.base,
    state:()=>({...this.kept(),can:fx.can,off:fx.off||(fx.noiseOff?'noise':''),loading:fx.loading>0,since:fx.since}),
    preview:()=>this.previewVideo(),choose:choice=>this.choose(choice),picture:data=>this.keepPicture(data),
    onClose:()=>{fx.panel=null;this.dropPreview();this.emit();}});
   this.effectsModule().catch(()=>{fx.can={background:false,noise:false};fx.panel?.refresh();});
  }
  this.emit();return this.effectsState();
 }
 effectsState(){
  const fx=this.fx;if(!fx.adapter)return null;const {choice,picture}=this.kept();
  return {background:choice.background,noise:choice.noise,own:!!picture,on:{background:!!fx.video,noise:!!fx.audio},can:fx.can?{...fx.can}:null,
   off:fx.off,noiseOff:!!fx.noiseOff,open:!!fx.panel};
 }
 async effectsModule(){
  const fx=this.fx;if(!fx.adapter)throw Error('unsupported');
  if(!fx.module){
   fx.loading++;fx.since||=Date.now();fx.panel?.refresh(false);
   try{const module=await fx.adapter.loader();fx.can={background:!!module.canBackground(),noise:!!module.canNoise()};fx.module=module;}
   finally{if(!--fx.loading)fx.since=0;fx.panel?.refresh();this.emit();}
  }
  return fx.module;
 }
 // Noise removal's 48 kHz audio context, while the choice wants it and the page can run one.
 audioContext(){
  const fx=this.fx;
  if(!fx.adapter||!this.kept().choice.noise||typeof globalThis.AudioContext!=='function'||typeof globalThis.AudioWorkletNode!=='function')return null;
  if(!fx.context||fx.context.state==='closed'){try{fx.context=new AudioContext({sampleRate:48000,latencyHint:'interactive'});}catch{fx.context=null;}}
  return fx.context;
 }
 // A background's picture as LiveKit's processor takes it: one of the release's, drawn once into a JPEG here, or the own.
 image(background){
  if(background==='own')return Promise.resolve(this.kept().picture);
  if(!BACKGROUNDS.includes(background))return Promise.resolve(null);
  const images=this.fx.images;
  if(!images.has(background))images.set(background,drawnPicture(this.fx.adapter.base+'bg-'+background+'.svg').catch(error=>{images.delete(background);throw error;}));
  return images.get(background);
 }
 async processor(track,choice){
  const fx=this.fx,module=await this.effectsModule();
  if(!fx.can.background)throw Error('unsupported');
  const image=choice.background==='blur'?null:await this.image(choice.background);
  if(choice.background!=='blur'&&!image)throw Error('picture');
  fx.loading++;fx.since||=Date.now();fx.panel?.refresh(false);
  try{
   const processor=await module.backgroundProcessor({base:fx.adapter.base,choice:{background:choice.background,image},onFrame:ms=>this.frameTook(track,ms)});
   await track.setProcessor(processor,true);fx.video={track,processor};fx.slowness.reset();if(fx.off==='failed')fx.off='';
   return processor;
  }finally{if(!--fx.loading)fx.since=0;fx.panel?.refresh(false);}
 }
 /** The camera's chosen background, set on its new track before the track is sent. One that can't start keeps the
  * camera off: the person chose not to show their room. */
 async withBackground(track){
  const fx=this.fx,choice=this.kept().choice;
  if(!fx.adapter||choice.background==='none'||fx.paused)return;
  try{await this.processor(track,choice);}
  catch{track.stop();fx.video=null;fx.off='failed';fx.panel?.refresh();this.emit();throw Error(effectWord('backgroundFailed',this.locale()));}
 }
 // Each processed picture's time: a background that is too slow for the device turns off for the rest of the call.
 frameTook(track,ms){
  const fx=this.fx;if(fx.video?.track!==track||fx.paused)return;
  if(!fx.slowness.feed(ms))return;
  fx.paused=true;fx.off='slow';fx.video=null;track.stopProcessor?.().catch(()=>{});fx.panel?.refresh();this.emit();
 }
 /** Noise removal on the microphone the call sends, while the choice wants it: RNNoise in this page's audio context. If
  * it can't run (or the page won't let the context run), the plain microphone is sent and the state says so. */
 async withNoise(){
  const fx=this.fx,choice=this.kept().choice,track=this.room?.localParticipant?.getTrackPublication?.(this.Track?.Source?.Microphone)?.track;
  if(!fx.adapter||!track)return;
  // Only the last change counts: a switch turned off while the noise removal loaded leaves it off.
  const turn=++fx.noiseTurn,stale=()=>turn!==fx.noiseTurn||this.room?.localParticipant?.getTrackPublication?.(this.Track?.Source?.Microphone)?.track!==track;
  if(!choice.noise){if(fx.audio||track.getProcessor?.()){fx.audio=null;await track.stopProcessor?.().catch(()=>{});}fx.noiseOff=false;this.emit();return;}
  if(fx.audio?.track===track)return;
  try{
   const module=await this.effectsModule();if(stale())return;if(!fx.can.noise)throw Error('unsupported');
   const context=this.audioContext();if(!context)throw Error('unsupported');
   await track.setAudioContext(context);await track.setProcessor(module.noiseProcessor({base:fx.adapter.base}));
   if(stale()){if(turn!==fx.noiseTurn&&!this.kept().choice.noise)await track.stopProcessor().catch(()=>{});return;}
   if(context.state!=='running'){await track.stopProcessor().catch(()=>{});throw Error('suspended');}
   fx.audio={track};fx.noiseOff=false;
  }catch{if(turn!==fx.noiseTurn)return;fx.audio=null;fx.noiseOff=true;}
  fx.panel?.refresh(false);this.emit();
 }
 /** A new choice from the panel: kept on this device, and taken at once by what is on. */
 async choose(next){
  const fx=this.fx,before=this.kept().choice,choice=effectsChoice(next);
  fx.kept={...this.kept(),choice};fx.keep.write({choice});
  if(choice.background!==before.background){fx.paused=false;if(fx.off==='slow'||fx.off==='failed'||fx.off==='unchanged')fx.off='';await this.rebackground().catch(()=>{fx.off='unchanged';});}
  if(choice.noise!==before.noise)await this.withNoise();
  fx.panel?.refresh();this.emit();
 }
 /** The person's own picture (a JPEG made in the panel), or none: kept on this device, and shown at once if chosen.
  * (Not `picture`: that name is the pictures' room's.) */
 async keepPicture(data){
  const fx=this.fx,picture=pictureData(data);fx.kept={...this.kept(),picture};fx.keep.write({picture});
  if(picture&&this.kept().choice.background==='own')await this.rebackground().catch(()=>{fx.off='unchanged';});
  this.emit();
 }
 // The camera as sent: in the pictures' room (the Forum's way), or in the call's own room (a view that joins with it).
 cameraTrack(){return this.sent('camera')?.track||this.room?.localParticipant?.getTrackPublication?.(this.Track?.Source?.Camera)?.track||null;}
 // The camera already sent takes the choice: switched in place, set, or taken off; a camera that is off takes it when on.
 async rebackground(){
  const fx=this.fx,choice=this.kept().choice,track=this.cameraTrack();
  if(!track)return;
  if(choice.background==='none'){if(fx.video){fx.video=null;await track.stopProcessor();}return;}
  if(fx.video?.track===track){
   const image=choice.background==='blur'?null:await this.image(choice.background);
   await fx.module.switchBackground(fx.video.processor,{background:choice.background,image});return;
  }
  await this.processor(track,choice);
 }
 // The person's own camera as sent, for the panel: a video of its track while it is on.
 previewVideo(){
  const fx=this.fx,track=this.cameraTrack();
  if(!track){this.dropPreview();return null;}
  if(fx.preview?.track!==track){this.dropPreview();const video=track.attach();video.muted=true;video.playsInline=true;fx.preview={track,video};}
  return fx.preview.video;
 }
 dropPreview(){const preview=this.fx.preview;if(!preview)return;this.fx.preview=null;preview.track.detach?.(preview.video);preview.video.remove();}
 // What the call's effects hold ends with the call or its move to another room; the choice stays kept.
 dropEffects(){const fx=this.fx;fx.panel?.close();fx.panel=null;this.dropPreview();fx.video=null;fx.audio=null;fx.slowness.reset();}
 /** Read one text aloud with this device's own voice, or stop reading. Answers when it starts; `me.reading` says when it ends. */
 async say(value){
  const locale=this.locale(),request=sayRequest(value,locale);
  if(request.stop){this.hush();return {reading:false};}
  if(!this.room||this.status!=='joined')throw Error(callWord('none',locale));
  if(this.deafened)return {reading:false,deafened:true};
  if(this.reading)throw Error(callWord('saying',locale));
  const voice=await this.voice(request.lang||locale);
  if(!voice||typeof this.Utterance!=='function')throw Error(callWord('noVoice',locale));
  if(!this.room||this.deafened||this.reading)return {reading:false};
  const utterance=new this.Utterance(request.text);utterance.voice=voice;utterance.lang=voice.lang;
  const done=()=>{if(this.reading!==utterance)return;this.reading=null;this.bar();this.emit();};
  utterance.onend=done;utterance.onerror=done;
  this.reading=utterance;this.synth.speak(utterance);this.bar();this.emit();return {reading:true};
 }
 async voice(lang){
  if(!this.synth||typeof this.synth.getVoices!=='function')return null;
  let found=localVoice(this.synth.getVoices(),lang);if(found||this.synth.getVoices().length)return found;
  // A page's voices may load a moment after it opens.
  await new Promise(resolve=>{const timer=setTimeout(resolve,CALL_LIMITS.voicesMs);this.synth.addEventListener?.('voiceschanged',()=>{clearTimeout(timer);resolve();},{once:true});});
  return localVoice(this.synth.getVoices(),lang);
 }
 hush(){if(!this.reading)return;this.reading=null;try{this.synth.cancel();}catch{}this.bar();this.emit();}
 leave(reason='left'){if(this.room){const room=this.room;this.room=null;room.disconnect().catch(()=>{});}this.ended(reason);}
 ended(reason){
  if(this.status==='left'||this.status==='failed')return;
  this.clear();
  this.status=reason==='failed'?'failed':'left';this.reason=reason;if(active===this)active=null;
  this.allowed.clear();this.agreed.clear();
  const fx=this.fx;fx.context?.close?.().catch(()=>{});fx.context=null;fx.paused=false;fx.off='';fx.noiseOff=false;this.emit();
 }
 // The room, and what was drawn, heard and read in it: at the end of the call, and when it moves to another room.
 clear(){
  if(this.room){const room=this.room;this.room=null;room.disconnect().catch(()=>{});}
  this.closePictures();this.dropListening();this.dropCaptions();this.hush();this.dropEffects();this.unwatchCameras();
  clearTimeout(this.timer);for(const sound of this.sounds.values())sound.remove();this.sounds.clear();
  for(const id of [...this.tiles.keys()])this.drop(id);this.layer?.remove();this.layer=null;this.strip?.remove();this.strip=null;
 }
 attach(track,participant){
  if(track.kind!=='audio')return this.changed();
  const sound=track.attach();sound.hidden=true;sound.dataset.key=participant.identity;this.sounds.set(track.sid||track,sound);this.root.append(sound);this.levels();
  if(this.speakerId&&typeof sound.setSinkId==='function')sound.setSinkId(this.speakerId).catch(()=>{});
 }
 detach(track){const sound=this.sounds.get(track.sid||track);if(sound){track.detach(sound);sound.remove();this.sounds.delete(track.sid||track);}this.changed();}
 levels(){
  for(const participant of this.room?.remoteParticipants?.values()||[])
   participant.setVolume?.(this.deafened?0:this.volumes.get(participant.identity)??1);
 }
 // Many events come at once (a join brings several); the state and tiles are rebuilt once, a frame later.
 changed(){clearTimeout(this.timer);this.timer=setTimeout(()=>{this.levels();this.draw();this.followMicrophone();this.bar();this.fx.panel?.refresh(false);this.emit();},16);}
 people(){
  const room=this.room;if(!room)return [];
  const speaking=new Set((room.activeSpeakers||[]).map(p=>p.identity)),pictures=this.pictures?.room;
  const shows=new Map((pictures?[pictures.localParticipant,...pictures.remoteParticipants.values()]:[]).map(p=>[p.identity,p]));
  const row=(p,me)=>({key:plain(p.identity,CALL_LIMITS.key),name:plain(p.name||p.identity,CALL_LIMITS.name),me,speaking:speaking.has(p.identity),
   microphone:!!p.isMicrophoneEnabled,camera:!!(p.isCameraEnabled||shows.get(p.identity)?.isCameraEnabled),screen:!!(p.isScreenShareEnabled||shows.get(p.identity)?.isScreenShareEnabled)});
  return [row(room.localParticipant,true),...[...room.remoteParticipants.values()].map(p=>row(p,false))].slice(0,CALL_LIMITS.people);
 }
 /** What the view hears: the call's status and its people, never media. */
 state(){
  const people=this.people(),me=people.find(p=>p.me)||null;
  return {status:this.status,...(this.reason&&this.status!=='joined'?{reason:this.reason}:{}),host:this.host||null,
   me:me?{key:me.key,name:me.name,microphone:me.microphone,camera:me.camera,screen:me.screen,deafened:this.deafened,listening:!!this.listening,reading:!!this.reading}:null,
   people:people.map(({me,...p})=>p),placed:!!this.box||!!this.boxes?.length,
   // The pictures' own room: open, whether the person watches there, whether a picture's place is in view now, and whether
   // the room ended by itself. `shares`: this browser can share a screen. `listens`: this container can turn speech to text.
   // `moves`: a join while in the call moves it to that room.
   video:{open:!!this.pictures,watching:!!this.pictures?.watch&&this.pictures.room.localParticipant?.permissions?.canSubscribe!==false,
    seen:!!this.boxes?.length&&document.visibilityState!=='hidden',dropped:!!this.dropped,shares:typeof globalThis.navigator?.mediaDevices?.getDisplayMedia==='function'},
   listens:typeof this.speech?.transcribe==='function',moves:true,effects:this.effectsState(),
   // `cameras`: how many cameras this device has, so the view offers a choice when there is more than one (`camera`).
   cameras:this.cameraList.length,
   // `microphones`, `speakers`: how many of each this device has to choose between (`devices`); speakers only where this
   // browser can choose one. `unplugged`: a chosen one taken away during the call, now the system's default.
   microphones:deviceCount(this.inputs),speakers:deviceCount(this.outputs),unplugged:[...this.unplugged],
   // `device`, `service`: where this container can turn speech into captions; the last lines heard, each with its number.
   captions:this.captionState()};
 }
 emit(){try{this.onState(this.state());}catch{}}
 // Every picture there is now, in the call's room and in the pictures' own: shared screens first, then cameras.
 shown(){
  const found=[];
  for(const room of [this.room,this.pictures?.room])if(room)for(const p of [room.localParticipant,...room.remoteParticipants.values()])
   for(const publication of p.trackPublications.values())
    if(publication.kind==='video'&&publication.track&&!publication.isMuted)found.push({p,publication,screen:publication.source===this.Track.Source.ScreenShare});
  return found.sort((a,b)=>b.screen-a.screen);
 }
 // The tiles: the container's own layer over the place the view marked for them all, or over the frame with each picture
 // in the place marked for it.
 draw(){
  const room=this.room,boxes=this.boxes;
  if(!room||!this.box&&!boxes?.length){this.layer?.remove();this.layer=null;for(const id of [...this.tiles.keys()])this.drop(id);return;}
  if(!this.layer){
   this.layer=document.createElement('div');this.layer.className='pc-call-tiles';this.layer.setAttribute('aria-label',callWord('inCall',this.locale()));
   if(getComputedStyle(this.root).position==='static')this.root.style.position='relative';
   this.root.append(this.layer);
  }
  const frame=this.frame,box=this.box||{x:0,y:0,width:frame.clientWidth,height:frame.clientHeight};
  Object.assign(this.layer.style,{position:'absolute',left:frame.offsetLeft+box.x+'px',top:frame.offsetTop+box.y+'px',width:box.width+'px',height:box.height+'px',
   display:boxes?'block':'grid',gap:'4px',pointerEvents:'none',overflow:'hidden',zIndex:'2'});
  const all=this.shown(),shown=boxes?boxes.flatMap(place=>{const found=all.find(({p,screen})=>p.identity===place.key&&screen===(place.what==='screen'));return found?[{...found,place}]:[];}):all.slice(0,CALL_LIMITS.tiles);
  const keep=new Set(),speaking=new Set((room.activeSpeakers||[]).map(p=>p.identity)),silent=new Set(this.people().filter(p=>!p.microphone).map(p=>p.key)),columns=Math.ceil(Math.sqrt(shown.length||1));
  this.layer.style.gridTemplateColumns=boxes?'':'repeat('+columns+',minmax(0,1fr))';
  for(const {p,publication,screen,place} of shown){
   const id=publication.trackSid;if(keep.has(id))continue;keep.add(id);let tile=this.tiles.get(id);
   if(!tile){
    tile=document.createElement('figure');tile.className='pc-call-tile';Object.assign(tile.style,{margin:'0',minWidth:'0',minHeight:'0',background:'#000',borderRadius:'6px',overflow:'hidden'});
    const video=publication.track.attach();video.muted=true;video.playsInline=true;Object.assign(video.style,{width:'100%',height:'100%',objectFit:screen?'contain':'cover',display:'block'});
    const label=document.createElement('figcaption');Object.assign(label.style,{position:'absolute',left:'4px',bottom:'4px',font:'11px system-ui',color:'#fff',background:'rgba(0,0,0,.55)',padding:'1px 5px',borderRadius:'4px',maxWidth:'90%',overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'});
    tile.append(video,label);tile.track=publication.track;this.tiles.set(id,tile);this.layer.append(tile);
   }
   // The picture covers what the view says of its person, so the caption says their microphone is off.
   tile.lastChild.textContent=(place&&!screen&&silent.has(p.identity)?'🔇 ':'')+plain(p.name||p.identity,CALL_LIMITS.name);
   const ring=p.isSpeaking||speaking.has(p.identity)?'2px solid #3ba55d':'none';
   Object.assign(tile.style,place?{position:'absolute',left:place.x+'px',top:place.y+'px',width:place.width+'px',height:place.height+'px',boxSizing:'border-box',
     clipPath:'inset('+place.cut.map(edge=>Math.max(0,edge)+'px').join(' ')+')',outline:'none',border:ring==='none'?'0':ring,gridColumn:''}
    :{position:'relative',left:'',top:'',width:'',height:'',clipPath:'',border:'',outline:ring,gridColumn:screen&&shown.length>1?'1 / -1':''});
   if(!place)this.layer.append(tile);
  }
  for(const id of [...this.tiles.keys()])if(!keep.has(id))this.drop(id);
 }
 drop(id){
  const tile=this.tiles.get(id);if(!tile)return;this.tiles.delete(id);
  const video=tile.firstChild;tile.track?.detach?.(video);if(video?.srcObject)video.srcObject=null;tile.remove();
 }
 // The container's own bar while the call runs: what is on, Mute and Leave. The view can't cover or hide it.
 bar(){
  if(!this.room){this.strip?.remove();this.strip=null;return;}
  const locale=this.locale(),me=this.people()[0];
  if(!this.strip){
   this.strip=document.createElement('div');this.strip.className='pc-call-bar';this.strip.setAttribute('role','status');
   Object.assign(this.strip.style,{position:'absolute',left:'6px',bottom:'6px',zIndex:'3',display:'flex',gap:'6px',alignItems:'center',font:'12px system-ui',
    padding:'3px 6px',borderRadius:'6px',background:'rgba(20,24,28,.88)',color:'#fff',pointerEvents:'auto'});
   const what=document.createElement('span'),sound=document.createElement('button'),stop=document.createElement('button'),mute=document.createElement('button'),leave=document.createElement('button');
   for(const button of [sound,stop,mute,leave]){button.type='button';Object.assign(button.style,{font:'inherit',color:'inherit',background:'transparent',border:'1px solid currentColor',borderRadius:'4px',padding:'1px 6px',cursor:'pointer'});}
   mute.onclick=()=>{const on=!this.room?.localParticipant?.isMicrophoneEnabled;this.turn('microphone',on&&this.allowed.has('microphone')).then(()=>this.changed(),()=>this.changed());};
   leave.onclick=()=>this.leave('left');stop.onclick=()=>this.hush();
   // A page that may not play sound on its own (autoplay rules, as on the iPhone) plays it after this click.
   sound.onclick=()=>{this.room?.startAudio?.().then(()=>this.changed(),()=>this.changed());};
   this.strip.append(what,sound,stop,mute,leave);
   if(getComputedStyle(this.root).position==='static')this.root.style.position='relative';
   this.root.append(this.strip);
  }
  const [what,sound,stop,mute,leave]=this.strip.children;
  sound.textContent=callWord('sound',locale);sound.hidden=this.room.canPlaybackAudio!==false;
  what.textContent='● '+[callWord('inCall',locale),this.listening?callWord('listening',locale):'',this.captions?callWord('captions',locale)+(this.captions.company?' ('+this.captions.company+')':''):'',this.reading?callWord('reading',locale):'',
   me.camera?callWord('cameraOn',locale):'',me.screen?callWord('sharing',locale):''].filter(Boolean).join(' · ');
  stop.textContent=callWord('stop',locale);stop.hidden=!this.reading;
  mute.textContent=me.microphone?callWord('mute',locale):callWord('unmute',locale);mute.disabled=!this.allowed.has('microphone');
  leave.textContent=callWord('leave',locale);
 }
}
