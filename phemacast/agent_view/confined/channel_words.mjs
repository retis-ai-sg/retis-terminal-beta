/** What a view's channel itself says when it can't tell how a call ended, that the page isn't approved yet, how a
 * call failed (FAILURES), that the view must reload, or that the frame can't take a call now, in the viewer's language.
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
// How a call through the channel failed, by the failure kind the Terminal gives its result (composition_resolution.py
// resolution_failure). A Chinese window's Watch said 「無法更新：The source failed before returning a verified result.」;
// these now reach a view in its viewer's language as well (release 0.3.1, H12).
export const FAILURES={
 'authentication-required':'Source authentication expired. Reload this Phema to refresh its session.',
 'access-denied':'Source access was denied. Check the current account and source permissions.',
 'points-insufficient':'Not enough Plaza points for this request.',
 'request-rejected':'The source rejected the request.',
 'input-rejected':'The source rejected the supplied inputs.',
 'request-conflict':'The source reports a conflicting or unfinished request. Check its result before retrying.',
 'source-unavailable':'The source is unavailable.',
 'source-busy':'The source is busy. Wait for its current request to finish.',
 'site-busy':'The site is busy. Try again shortly.',
 'ai-points-limit':'This step would pass the points AI apps may spend today in this Terminal window. Raise the limit in Settings → AI apps, or allow more points when the AI app asks.',
 'source-timeout':'The source timed out. Check its result before retrying.',
 'source-failed':'The source failed before returning a verified result.',
 // The page isn't approved yet in this window: the view says so at once.
 'permission-required':PERMISSION_REQUIRED,
};
// The channel says these when the page changed under an open view (composition-channel.mjs read): the view's own code
// gets them in its viewer's language too, as the banner already shows them (renderer.mjs; release 0.3.1, N5).
export const PHEMA_CHANGED='The Phema changed. Reload this view before another operation.';
export const MOUNT_CHANGED='The mounted parameters or generation changed. Reload this view before another operation.';
// The frame says this when it can't take a view's call now: 16 of its calls are still on their way, or the call isn't
// one it takes (frame.mjs). Views that try again shortly key on the English (release 0.3.1).
export const UNAVAILABLE='Operation is unavailable';
// What a view's script holds when it keys on one: the sentence's opening words (a lookup by the whole sentence, or a
// check such as /^Operation timed out\b/).
const NAMED={[UNCERTAIN]:'Delivery is uncertain',[TIMED_OUT]:'Operation timed out',[PERMISSION_REQUIRED]:'This page needs approval',
 [FAILURES['authentication-required']]:'Source authentication expired',[FAILURES['access-denied']]:'Source access was denied',
 [FAILURES['points-insufficient']]:'Not enough Plaza points',[FAILURES['request-rejected']]:'The source rejected the request',
 [FAILURES['input-rejected']]:'The source rejected the supplied inputs',[FAILURES['request-conflict']]:'The source reports a conflicting',
 [FAILURES['source-unavailable']]:'The source is unavailable',[FAILURES['source-busy']]:'The source is busy',
 [FAILURES['site-busy']]:'The site is busy',[FAILURES['ai-points-limit']]:'This step would pass the points AI apps',
 [FAILURES['source-timeout']]:'The source timed out',[FAILURES['source-failed']]:'The source failed',
 [PHEMA_CHANGED]:'The Phema changed',[MOUNT_CHANGED]:'The mounted parameters or generation changed',[UNAVAILABLE]:'Operation is unavailable'};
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
  fr:'Cette page doit être approuvée pour charger cette vue. Appuyez sur « Approbation requise » dans la barre de titre de la fenêtre.'},
 [FAILURES['authentication-required']]:{'zh-Hant':'來源的登入已過期。請重新載入此 Phema 以更新連線。','zh-Hans':'来源的登录已过期。请重新载入此 Phema 以更新连接。',
  ja:'ソースのログインの有効期限が切れました。この Phema を再読み込みして接続を更新してください。',
  es:'La sesión de la fuente caducó. Vuelve a cargar este Phema para renovar su sesión.',
  fr:'La session de la source a expiré. Rechargez ce Phema pour renouveler sa session.'},
 [FAILURES['access-denied']]:{'zh-Hant':'來源拒絕存取。請檢查目前的帳戶與來源權限。','zh-Hans':'来源拒绝访问。请检查当前的账户与来源权限。',
  ja:'ソースへのアクセスが拒否されました。現在のアカウントとソースの権限を確認してください。',
  es:'La fuente denegó el acceso. Revisa la cuenta actual y los permisos de la fuente.',
  fr:'La source a refusé l’accès. Vérifiez le compte actuel et les autorisations de la source.'},
 [FAILURES['points-insufficient']]:{'zh-Hant':'Plaza 點數不足，無法完成這個要求。','zh-Hans':'Plaza 点数不足，无法完成这个请求。',
  ja:'Plaza ポイントが足りないため、この依頼を実行できません。',es:'No hay suficientes puntos de Plaza para esta solicitud.',fr:'Pas assez de points Plaza pour cette demande.'},
 [FAILURES['request-rejected']]:{'zh-Hant':'來源拒絕了這個要求。','zh-Hans':'来源拒绝了这个请求。',ja:'ソースがこの依頼を拒否しました。',
  es:'La fuente rechazó la solicitud.',fr:'La source a refusé la demande.'},
 [FAILURES['input-rejected']]:{'zh-Hant':'來源不接受所提供的輸入。','zh-Hans':'来源不接受所提供的输入。',ja:'ソースは渡された入力を受け付けませんでした。',
  es:'La fuente rechazó los datos enviados.',fr:'La source a refusé les données envoyées.'},
 [FAILURES['request-conflict']]:{'zh-Hant':'來源回報有衝突或尚未完成的要求。請先查看結果再重試。','zh-Hans':'来源报告有冲突或尚未完成的请求。请先查看结果再重试。',
  ja:'ソースから、競合しているか終わっていない依頼があると報告されました。結果を確認してから再試行してください。',
  es:'La fuente indica una solicitud en conflicto o sin terminar. Comprueba su resultado antes de reintentar.',
  fr:'La source signale une demande en conflit ou inachevée. Vérifiez son résultat avant de réessayer.'},
 [FAILURES['source-unavailable']]:{'zh-Hant':'來源目前無法使用。','zh-Hans':'来源当前无法使用。',ja:'ソースは現在利用できません。',
  es:'La fuente no está disponible.',fr:'La source n’est pas disponible.'},
 [FAILURES['source-busy']]:{'zh-Hant':'來源忙碌中，請等它完成目前的要求。','zh-Hans':'来源繁忙，请等它完成当前的请求。',
  ja:'ソースが処理中です。現在の依頼が終わるまでお待ちください。',es:'La fuente está ocupada. Espera a que termine su solicitud actual.',
  fr:'La source est occupée. Attendez qu’elle termine sa demande en cours.'},
 [FAILURES['site-busy']]:{'zh-Hant':'網站忙碌中，請稍後再試。','zh-Hans':'网站繁忙，请稍后再试。',ja:'サイトが混み合っています。しばらくしてからもう一度お試しください。',
  es:'El sitio está ocupado. Inténtalo de nuevo en un momento.',fr:'Le site est occupé. Réessayez dans un instant.'},
 [FAILURES['ai-points-limit']]:{'zh-Hant':'這一步會超過 AI 應用程式今天在此終端視窗可花費的點數。請在「設定 → AI 應用程式」提高上限，或在 AI 應用程式要求時允許更多點數。',
  'zh-Hans':'这一步会超过 AI 应用今天在此终端窗口可花费的点数。请在“设置 → AI 应用”提高上限，或在 AI 应用请求时允许更多点数。',
  ja:'この操作は、このターミナルウィンドウでAIアプリが今日使えるポイントを超えます。「設定 → AIアプリ」で上限を上げるか、AIアプリに求められたときに追加のポイントを許可してください。',
  es:'Este paso superaría los puntos que las aplicaciones de IA pueden gastar hoy en esta ventana del Terminal. Sube el límite en Configuración → Aplicaciones de IA, o permite más puntos cuando la aplicación de IA lo pida.',
  fr:'Cette étape dépasserait les points que les applications d’IA peuvent dépenser aujourd’hui dans cette fenêtre du Terminal. Relevez la limite dans Paramètres → Applications d’IA, ou autorisez plus de points quand l’application d’IA le demande.'},
 [FAILURES['source-timeout']]:{'zh-Hant':'來源逾時。請先查看結果再重試。','zh-Hans':'来源超时。请先查看结果再重试。',
  ja:'ソースが時間内に応答しませんでした。結果を確認してから再試行してください。',es:'La fuente no respondió a tiempo. Comprueba su resultado antes de reintentar.',
  fr:'La source n’a pas répondu à temps. Vérifiez son résultat avant de réessayer.'},
 [FAILURES['source-failed']]:{'zh-Hant':'來源在傳回可驗證的結果前失敗了。','zh-Hans':'来源在返回可验证的结果前失败了。',
  ja:'ソースは検証できる結果を返す前に失敗しました。',es:'La fuente falló antes de devolver un resultado verificado.',
  fr:'La source a échoué avant de renvoyer un résultat vérifié.'},
 [PHEMA_CHANGED]:{'zh-Hant':'Phema 已變更。請先重新載入此畫面，再進行其他操作。','zh-Hans':'Phema 已更改。请先重新载入此画面，再进行其他操作。',
  ja:'Phema が変更されました。次の操作の前にこのビューを再読み込みしてください。',es:'El Phema cambió. Vuelve a cargar esta vista antes de otra operación.',
  fr:'Le Phema a changé. Rechargez cette vue avant une autre opération.'},
 [MOUNT_CHANGED]:{'zh-Hant':'此畫面所用的參數已變更，或頁面已重新執行。請先重新載入此畫面，再進行其他操作。',
  'zh-Hans':'此画面所用的参数已更改，或页面已重新运行。请先重新载入此画面，再进行其他操作。',ja:'このビューのパラメーターが変更されたか、ページが再実行されました。次の操作の前にこのビューを再読み込みしてください。',
  es:'Los parámetros de esta vista cambiaron o la página se volvió a ejecutar. Vuelve a cargar esta vista antes de otra operación.',
  fr:'Les paramètres de cette vue ont changé ou la page a été réexécutée. Rechargez cette vue avant une autre opération.'},
 [UNAVAILABLE]:{'zh-Hant':'目前無法執行這項操作。請稍候再試；若一直如此，請重新載入此 Phema。','zh-Hans':'目前无法执行这项操作。请稍候再试；若一直如此，请重新载入此 Phema。',
  ja:'現在この操作を実行できません。しばらくしてからもう一度お試しください。続く場合は、この Phema を再読み込みしてください。',
  es:'Esta operación no está disponible ahora. Inténtalo de nuevo en un momento; si sigue así, vuelve a cargar este Phema.',
  fr:'Cette opération n’est pas disponible pour le moment. Réessayez dans un instant ; si cela continue, rechargez ce Phema.'}};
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
