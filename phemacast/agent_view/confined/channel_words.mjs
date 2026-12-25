/** What a view's channel itself says when it can't tell how a call ended, or that the page isn't approved yet, in the
 * viewer's language.
 *
 * The container says the first when the delivery of a call through a composition channel is uncertain
 * (candidate/composition-channel.mjs); a frame says the second when a call gets no answer in time (frame.mjs, and the
 * script frame in candidate/host.mjs). Both reach the view's own code as an Error, and most views show error.message
 * as it came, so a Chinese window read them in English (2026-12-21). Their English stays the key: a view whose own
 * script names one keys its own words or checks on that English (its own translation, or "still running"), so it gets
 * it as written; every other view gets it in its viewer's language (context.locale). Anything else passes as it came. */
export const UNCERTAIN='Delivery is uncertain. Check the owning agent history before another action.';
export const TIMED_OUT='Operation timed out; inspect status before retrying';
// The container says this when the Terminal refused a view's call because the window hasn't approved the page yet:
// the view hears it at once, and loads once the page is approved.
export const PERMISSION_REQUIRED="This page needs approval before this view loads. Press Approval required in the window's title bar.";
// What a view's script holds when it keys on one: the sentence's opening words (a lookup by the whole sentence, or a
// check such as /^Operation timed out\b/).
const NAMED={[UNCERTAIN]:'Delivery is uncertain',[TIMED_OUT]:'Operation timed out',[PERMISSION_REQUIRED]:'This page needs approval'};
export const CHANNEL_WORDS={
 [UNCERTAIN]:{'zh-Hant':'無法確定要求是否已送達。請先查看該代理的紀錄，再進行下一步。','zh-Hans':'无法确定请求是否已送达。请先查看该代理的记录，再进行下一步。',
  ja:'要求が届いたかどうか確認できません。次の操作の前に、そのエージェントの履歴を確認してください。',
  es:'No se pudo confirmar que la solicitud llegara. Revisa el historial del agente antes de hacer otra operación.',
  fr:'Impossible de confirmer que la demande est arrivée. Consultez l’historique de l’agent avant une autre action.'},
 [TIMED_OUT]:{'zh-Hant':'沒有及時收到回應，操作可能仍在進行。請先確認結果再重試。','zh-Hans':'没有及时收到回应，操作可能仍在进行。请先确认结果再重试。',
  ja:'時間内に応答がありませんでした。操作はまだ続いている可能性があります。結果を確認してから再試行してください。',
  es:'No llegó respuesta a tiempo; la operación puede seguir en curso. Comprueba el resultado antes de reintentar.',
  fr:'Aucune réponse à temps ; l’opération est peut-être encore en cours. Vérifiez le résultat avant de réessayer.'},
 [PERMISSION_REQUIRED]:{'zh-Hant':'此頁面需要核准，此畫面才會載入。請按視窗標題列的「需要核准」。','zh-Hans':'此页面需要批准，此画面才会载入。请按窗口标题栏的“需要批准”。',
  ja:'このビューを読み込むには、このページの承認が必要です。ウィンドウのタイトルバーの「承認が必要です」を押してください。',
  es:'Esta página necesita aprobación para cargar esta vista. Pulsa «Se requiere aprobación» en la barra de título de la ventana.',
  fr:'Cette page doit être approuvée pour charger cette vue. Appuyez sur « Approbation requise » dans la barre de titre de la fenêtre.'}};
/** The words' language for a view's locale: zh-TW and zh-HK read Traditional Chinese, other zh Simplified. */
export function channelLanguage(locale){
 const code=String(locale||'en');
 return /^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase();
}
/** Whether the view's own script names this sentence of the channel's, so it gets the English it keys on. A view keeps
 * the English when its own script contains the sentence's opening words (NAMED), matched case-sensitively anywhere in
 * the script, comments included (an unbundled view's comments ship with it). A view that checks these sentences must
 * use those exact words. */
export function namesSentence(script,message){return typeof script==='string'&&Object.hasOwn(NAMED,message)&&script.includes(NAMED[message]);}
/** `message` as the view gets it: one of the channel's own sentences in the viewer's language, unless the view's own
 * script names it; anything else as it came. */
export function channelText(message,locale,script){
 if(typeof message!=='string'||!Object.hasOwn(CHANNEL_WORDS,message)||namesSentence(script,message))return message;
 return CHANNEL_WORDS[message][channelLanguage(locale)]||message;
}
