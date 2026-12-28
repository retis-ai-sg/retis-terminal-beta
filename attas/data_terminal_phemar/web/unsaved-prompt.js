/**
 * Before one Phema closes inside the Terminal (its Close on the canvas or in its own window): when it holds unsaved
 * work, ask Save, Don't Save or Cancel (Alvin, 2026-12-06). Generic: the items and their save steps come from
 * unsaved-work.js; this only shows them and runs Save. The Retis Terminal app asks the same itself, natively, when a
 * window closes or the app quits.
 *
 * When its views keep content in its window, which the close takes with it, ask Close or Cancel first, with the same
 * dialog and its own heading (Alvin, 2026-12-14). A reload or quit asks neither of these about it.
 */
import {translate,currentLocale} from './i18n.js';

const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/** One item as the person reads it: its Phema's or dialog's own title, and what is unsaved. */
export function itemText(item,t){
  if(item.kind==='workspace')return [t('Workspace'),item.state==='saving'?t('Saving…'):t("Couldn't save: {0}",item.what)];
  if(item.kind==='dialog')return [item.label||t('Dialog'),t('Changes not applied')];
  return [item.label||t('Phema'),item.what];
}

/** The dialog both questions use: the Terminal's own dialog, a heading, the body and the buttons. It is never counted as
 * the person's unsaved work (data-unsaved-ignore). */
function shell({className='',id,heading,body,buttons}){
  const dialog=document.createElement('dialog');
  dialog.className=('config-dialog unsaved-dialog '+className).trim();dialog.setAttribute('data-unsaved-ignore','');dialog.setAttribute('aria-labelledby',id);
  dialog.innerHTML=`<form method="dialog"><header class="config-dialog-header"><strong id="${id}">${esc(heading)}</strong></header>
      <div class="config-dialog-body">${body}</div>
      <footer class="config-dialog-footer">${buttons}</footer></form>`;
  return dialog;
}

/**
 * Ask about `items` (unsaved-work.js items) before closing. Answers true when the close may go on (everything saved,
 * or Don't Save) and false on Cancel. `save(ids)` runs Save and answers [{id, saved, reason}].
 */
export function confirmClose(items,save,{locale=currentLocale(),root=document.body}={}){
  if(!items.length)return Promise.resolve(true);
  const t=(key,...args)=>translate(locale,key,...args);
  return new Promise(resolve=>{
    const savable=items.filter(item=>item.canSave);
    const rows=items.map(item=>{const [name,what]=itemText(item,t);
      return `<li data-id="${esc(item.id)}"><strong>${esc(name)}</strong>${what?`<span>${esc(what)}</span>`:''}${item.canSave?'':`<small>${esc(t('Open it to save'))}</small>`}<small role="alert" data-reason></small></li>`;}).join('');
    const dialog=shell({id:'unsaved-title',heading:t('Save changes before closing?'),body:`<ul class="unsaved-list">${rows}</ul><p role="status" data-wait hidden></p>`,
      buttons:`<button type="button" data-cancel>${esc(t('Cancel'))}</button><button type="button" data-discard>${esc(t("Don't Save"))}</button>
      <button type="button" class="button primary" data-save ${savable.length?'':'disabled'}>${esc(t('Save'))}</button>`});
    const finish=value=>{dialog.close();dialog.remove();resolve(value);};
    const buttons=[...dialog.querySelectorAll('footer button')],wait=dialog.querySelector('[data-wait]');
    dialog.querySelector('[data-cancel]').onclick=()=>finish(false);
    dialog.querySelector('[data-discard]').onclick=()=>finish(true);
    dialog.addEventListener('cancel',event=>{event.preventDefault();if(!buttons[0].disabled)finish(false);});
    dialog.querySelector('[data-save]').onclick=async()=>{
      // Each query shows that it waits and for how long (AGENTS.md, waiting and filling the window).
      for(const button of buttons)button.disabled=true;
      const started=Date.now(),tick=()=>{wait.textContent=t('Saving… {0} s',Math.floor((Date.now()-started)/1000));};
      tick();wait.hidden=false;const timer=setInterval(tick,1000);
      let results=[];try{results=await save(savable.map(item=>item.id));}finally{clearInterval(timer);wait.hidden=true;}
      const failed=results.filter(row=>!row.saved);
      // Only items that can't be saved from here are left: the person chooses for them.
      if(!failed.length&&savable.length===items.length){finish(true);return;}
      for(const row of results){const line=dialog.querySelector(`li[data-id="${CSS.escape(row.id)}"]`);if(!line)continue;
        if(row.saved)line.remove();else line.querySelector('[data-reason]').textContent=row.reason?t("Couldn't save: {0}",row.reason):t('Not saved.');}
      for(const button of buttons)button.disabled=false;
      const again=dialog.querySelector('[data-save]');again.textContent=t('Try again');
      again.disabled=!failed.length;
      if(!dialog.querySelector('li')){finish(true);}
    };
    root.append(dialog);dialog.showModal();(dialog.querySelector('[data-save]:not([disabled])')||dialog.querySelector('[data-cancel]')).focus();
  });
}

/**
 * Ask before a close that removes what its views keep in their window (unsaved-work.js `kept()` items):
 * each Phema and what it keeps, that it goes to Recently closed, and Close or Cancel. Cancel is in front, so a stray
 * Enter keeps everything. Answers true when the close may go on.
 */
export function confirmRemove(items,{locale=currentLocale(),root=document.body}={}){
  if(!items.length)return Promise.resolve(true);
  const t=(key,...args)=>translate(locale,key,...args);
  return new Promise(resolve=>{
    const names=[...new Set(items.map(item=>item.label).filter(Boolean))];
    const rows=items.map(item=>`<li data-id="${esc(item.id)}"><strong>${esc(item.label||t('Phema'))}</strong>${item.what?`<span>${esc(item.what)}</span>`:''}</li>`).join('');
    const dialog=shell({className:'keeps-dialog',id:'keeps-title',heading:names.length===1?t('Close {0}?',names[0]):t('Close these Phemas?'),
      body:`<p>${esc(t('Closing removes what it keeps:'))}</p><ul class="unsaved-list">${rows}</ul><p class="keeps-note">${esc(t('It goes to Recently closed, where you can reopen it as it was for 7 days.'))}</p>`,
      buttons:`<button type="button" data-cancel>${esc(t('Cancel'))}</button><button type="button" class="button primary" data-close>${esc(t('Close'))}</button>`});
    const finish=value=>{dialog.close();dialog.remove();resolve(value);};
    dialog.querySelector('[data-cancel]').onclick=()=>finish(false);
    dialog.querySelector('[data-close]').onclick=()=>finish(true);
    dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);});
    root.append(dialog);dialog.showModal();dialog.querySelector('[data-cancel]').focus();
  });
}

/**
 * Ask before closing a Phema that is open in Phema Edit (Alvin, 2026-12-27, #1048): each edit is applied at once, so the
 * close loses no edit, but it takes the page away. Cancel is in front, so a stray Enter keeps the page. Answers true when
 * the close may go on.
 */
export function confirmEditing(name,{locale=currentLocale(),root=document.body}={}){
  const t=(key,...args)=>translate(locale,key,...args);
  return new Promise(resolve=>{
    const dialog=shell({className:'editing-dialog',id:'editing-title',heading:t('Close {0}?',name||t('Phema')),
      body:`<p>${esc(t('This page is open in Phema Edit.'))} ${esc(t('It goes to Recently closed, where you can reopen it as it was for 7 days.'))}</p>`,
      buttons:`<button type="button" data-cancel>${esc(t('Cancel'))}</button><button type="button" class="button primary" data-close>${esc(t('Close'))}</button>`});
    const finish=value=>{dialog.close();dialog.remove();resolve(value);};
    dialog.querySelector('[data-cancel]').onclick=()=>finish(false);
    dialog.querySelector('[data-close]').onclick=()=>finish(true);
    dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);});
    root.append(dialog);dialog.showModal();dialog.querySelector('[data-cancel]').focus();
  });
}
