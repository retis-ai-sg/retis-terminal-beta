// A Retis Window before its page's modules have loaded (floating layout). Loading every module can take a while when
// several windows open at once, so this plain script, which runs at once:
// - takes the window's Browser lock, so the Terminal page sees the window open while it loads (window-bus.js then uses
//   this lock, retisEarlyHold, instead of taking its own);
// - counts the seconds on the loading line until the page draws itself (AGENTS.md: every wait shows its seconds), in
//   the line's own language (start-language.js, just before this).
(() => {
  const params = new URLSearchParams(location.search);
  const terminal = params.get('terminalWindow') || '', key = params.get('browser') || '';
  // A Settings window shows no Phema, so it holds no Browser's lock.
  if (!params.get('panel') && /^[a-f0-9]{32}$/.test(terminal) && /^[A-Za-z0-9_-]{1,80}$/.test(key) && navigator.locks && navigator.locks.request) {
    window.retisEarlyHold = new Promise(resolve => {
      navigator.locks.request('phemacast-terminal-browser:' + terminal + ':' + key, {ifAvailable: true}, lock => {
        resolve(!!lock);
        if (lock) return new Promise(release => addEventListener('pagehide', release, {once: true}));
      }).catch(() => resolve(true));
    });
  }
  const started = Date.now();
  const tick = () => {
    const line = document.querySelector('#app .terminal-startup small');
    if (!line) return;
    if (!line.dataset.text) line.dataset.text = line.textContent;
    line.textContent = line.dataset.text + ' ' + Math.floor((Date.now() - started) / 1000) + (/^zh/.test(line.parentElement.lang) ? ' 秒' : ' s');
    setTimeout(tick, 1000);
  };
  // This script comes after the loading line in phema-window.html; DOMContentLoaded would wait for the modules.
  tick();
})();
