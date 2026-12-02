/** Consent before a person's request reaches an outside AI provider, in an agent's own view (phemacast/core/ai_consent.py).
 *
 * The view asks once, naming the provider and what is sent, before its first call to that provider; keeps the answer
 * with its other choices (the Phema parameter `ai_consent`, which the Terminal keeps); and sends the answer with every
 * call, as every call carries its full inputs. Its agent refuses a call to an outside provider without it
 * (status `consent-required`). A model on the person's own computer shares nothing and needs no consent.
 *
 * Import-free, so a view without a bundler can inline it (as attas/semiconductor_watch/release.py does). */
const VERSION=1,STATUS='consent-required',MAX=8;
const NAMES={anthropic:'Anthropic',claude:'Anthropic',openai:'OpenAI',gemini:'Google',google:'Google',bedrock:'Amazon Bedrock',
 mistral:'Mistral AI',deepseek:'DeepSeek',xai:'xAI',groq:'Groq',openrouter:'OpenRouter'};
const SAME={claude:'anthropic',gemini:'google'};
const WORDS={
 en:{title:'Send to {0}?',service:'This uses {0}, an outside AI provider. To answer, the app sends {0}: {1}. Nothing is sent until you agree.',
  own:'This uses your own {0} key. To answer, your Terminal sends {0}: {1}. Nothing is sent until you agree.',
  agree:'Agree and send',decline:'Not now',kept:'Your choice is kept with this window.'},
 'zh-Hant':{title:'要傳送給 {0} 嗎？',service:'這項功能使用外部 AI 服務商 {0}。為了產生回答，應用程式會把以下內容傳給 {0}：{1}。您同意前不會傳送任何內容。',
  own:'這項功能使用您自己的 {0} 金鑰。為了產生回答，您的 Terminal 會把以下內容傳給 {0}：{1}。您同意前不會傳送任何內容。',
  agree:'同意並傳送',decline:'暫不',kept:'您的選擇會保存在這個視窗。'},
 'zh-Hans':{title:'要发送给 {0} 吗？',service:'此功能使用外部 AI 服务商 {0}。为了生成回答，应用会把以下内容发送给 {0}：{1}。您同意前不会发送任何内容。',
  own:'此功能使用您自己的 {0} 密钥。为了生成回答，您的 Terminal 会把以下内容发送给 {0}：{1}。您同意前不会发送任何内容。',
  agree:'同意并发送',decline:'暂不',kept:'您的选择会保存在这个窗口。'},
 ja:{title:'{0} に送信しますか？',service:'この機能は外部の AI プロバイダー {0} を使用します。回答を作成するため、アプリは次の内容を {0} に送信します：{1}。同意するまで何も送信されません。',
  own:'この機能はご自身の {0} キーを使用します。回答を作成するため、Terminal は次の内容を {0} に送信します：{1}。同意するまで何も送信されません。',
  agree:'同意して送信',decline:'今はしない',kept:'この選択はこのウィンドウに保存されます。'},
 es:{title:'¿Enviar a {0}?',service:'Esto usa {0}, un proveedor de IA externo. Para responder, la app envía a {0}: {1}. No se envía nada hasta que aceptes.',
  own:'Esto usa tu propia clave de {0}. Para responder, tu Terminal envía a {0}: {1}. No se envía nada hasta que aceptes.',
  agree:'Aceptar y enviar',decline:'Ahora no',kept:'Tu elección se guarda con esta ventana.'},
 fr:{title:'Envoyer à {0} ?',service:'Ceci utilise {0}, un fournisseur d’IA externe. Pour répondre, l’app envoie à {0} : {1}. Rien n’est envoyé tant que vous n’avez pas accepté.',
  own:'Ceci utilise votre propre clé {0}. Pour répondre, votre Terminal envoie à {0} : {1}. Rien n’est envoyé tant que vous n’avez pas accepté.',
  agree:'Accepter et envoyer',decline:'Pas maintenant',kept:'Votre choix est conservé avec cette fenêtre.'},
};
const company=provider=>{const value=String(provider||'').trim().toLowerCase();return SAME[value]||value;};
const fill=(text,values)=>values.reduce((out,value,index)=>out.split('{'+index+'}').join(String(value)),text);

/** The language a view's words are in: any Traditional Chinese locale, Simplified, Japanese, Spanish, French, else English. */
function consentLanguage(locale){
 const value=String(locale||'');
 if(/^zh(-|_)(hant|tw|hk|mo)/i.test(value))return 'zh-Hant';
 if(/^zh/i.test(value))return 'zh-Hans';
 const code=value.slice(0,2).toLowerCase();return WORDS[code]?code:'en';
}
function providerName(provider){const value=String(provider||'').trim();return NAMES[value.toLowerCase()]||value;}
/** Whether `consents` (the view's `ai_consent`) hold the current consent for `provider`. */
function granted(consents,provider){
 const wanted=company(provider);
 return !!wanted&&Array.isArray(consents)&&consents.slice(0,MAX).some(row=>row&&typeof row==='object'&&company(row.provider)===wanted&&Number.isInteger(row.version)&&row.version>=VERSION);
}
/** Whether a call through `source` would reach an outside provider without consent (`local`: never). */
function needed(source,provider,consents){return source!=='local'&&!granted(consents,provider);}
/** `consents` with the current consent for `provider`, given `at` (an ISO time). */
function grant(consents,provider,at){
 const kept=(Array.isArray(consents)?consents:[]).filter(row=>row&&typeof row==='object'&&company(row.provider)!==company(provider));
 return [...kept,{provider:company(provider),version:VERSION,at:String(at||'').slice(0,40)}].slice(-MAX);
}
function withdraw(consents,provider){return (Array.isArray(consents)?consents:[]).filter(row=>row&&typeof row==='object'&&company(row.provider)!==company(provider));}
/** Only well-formed records, as a Phema's `ai_consent` parameter keeps them. */
function clean(consents){
 return (Array.isArray(consents)?consents:[]).filter(row=>row&&typeof row==='object'&&/^[A-Za-z0-9_-]{1,64}$/.test(String(row.provider||''))
  &&Number.isInteger(row.version)&&row.version>=1&&row.version<=1000).slice(0,MAX)
  .map(row=>({provider:String(row.provider),version:row.version,...(typeof row.at==='string'?{at:row.at.slice(0,40)}:{})}));
}
function consentWords(locale){return WORDS[consentLanguage(locale)];}
/** The question, drawn with the view's own DOM: who gets what, and Agree / Not now. `what` is in the viewer's language;
 * `via` is `own` when the person's own key is used (their Terminal sends it), else the app's service sends it. */
function consentBox({locale,provider,providerName:name,what,via='service',onAgree,onDecline}){
 const words=consentWords(locale),shown=name||providerName(provider);
 const node=(tag,className,text)=>{const element=document.createElement(tag);if(className)element.className=className;if(text!==undefined)element.textContent=text;return element;};
 const box=node('div','pc-ai-consent'),actions=node('div','pc-ai-consent-actions');
 box.setAttribute('role','group');box.setAttribute('aria-label',fill(words.title,[shown]));
 const agree=node('button','pc-ai-consent-agree',words.agree),decline=node('button','pc-ai-consent-decline',words.decline);
 agree.type='button';decline.type='button';agree.onclick=()=>onAgree&&onAgree();decline.onclick=()=>onDecline&&onDecline();
 actions.append(agree,decline);
 box.append(node('strong',null,fill(words.title,[shown])),node('p',null,fill(via==='own'?words.own:words.service,[shown,what])),
  node('p','pc-ai-consent-kept',words.kept),actions);
 return box;
}
export const aiConsent={VERSION,STATUS,consentLanguage,providerName,granted,needed,grant,withdraw,clean,consentWords,consentBox};
