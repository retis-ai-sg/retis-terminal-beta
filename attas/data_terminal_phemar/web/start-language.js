// The start screen's two lines in Chinese when the browser's own language is Chinese, on the Terminal's page and in a
// Retis Window (`data-start="window"`). The language chosen in this Terminal comes with its settings, once the page's
// modules have loaded; until then only the browser can say. A plain script right after those lines, so they are never
// seen in English first.
(() => {
  const language = String(navigator.language || '');
  if (!/^zh\b/i.test(language)) return;
  const simplified = /^zh-(hans|cn|sg)\b/i.test(language);
  const box = document.querySelector('#app .terminal-startup');
  if (!box) return;
  const [title, note] = box.dataset.start === 'window'
    ? simplified ? ['正在加载 Retis 窗口…', '正在连接到您的终端窗口。'] : ['正在載入 Retis 視窗…', '正在連線至您的終端視窗。']
    : simplified ? ['正在加载终端…', '正在连接并恢复您的工作区。'] : ['正在載入終端…', '正在連線並還原您的工作區。'];
  box.lang = simplified ? 'zh-Hans' : 'zh-Hant';
  box.querySelector('span').textContent = title;
  box.querySelector('small').textContent = note;
})();
