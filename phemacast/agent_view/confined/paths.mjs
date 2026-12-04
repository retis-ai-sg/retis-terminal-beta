/** Paths on a canvas, the host's side of the chart kit's canvas backend (phemacast/agent_view/kit/chart-canvas.mjs):
 * drawPaths(frames) draws each panel's paths and texts on its canvas, coloured as the page's own styles colour those
 * classes (Alvin approved the operation on 2026-12-03, chart catch-up P1b). A view's canvas offers it beside drawMesh
 * (raster.mjs); one call draws every panel of a frame. Nothing here takes a URL, an image, a gradient or a font name
 * from the view, and nothing reads pixels back; every count and size is bounded. */
// chars: every frame's paths together, so a call stays within the surface's 300,000-character crossing.
export const LIMITS = Object.freeze({frames: 8, items: 256, chars: 240000, texts: 200, text: 64, coordinate: 1e6, canvasPixels: 16000000});
const PATH = /^[MmLlHhVvZzAa0-9.,\s-]*$/, CLASSES = /^pc-[a-z0-9-]{1,40}(?: pc-[a-z0-9-]{1,40}){0,3}$/;
const finite = value => typeof value === 'number' && Number.isFinite(value) && Math.abs(value) <= LIMITS.coordinate;

/** The frames as given, or an Error saying what is wrong. `canvasOf` names a frame's canvas element. */
export function checked(frames, canvasOf) {
  if (!Array.isArray(frames) || !frames.length || frames.length > LIMITS.frames) throw Error(`Draw 1 to ${LIMITS.frames} panels at once.`);
  let chars = 0;
  return frames.map(frame => {
    const {size, clip, items} = frame || {}, canvas = canvasOf(frame?.canvas);
    if (!canvas || canvas.localName !== 'canvas') throw Error('Paths are drawn on a canvas.');
    if (!(Array.isArray(size) && size.length === 2 && size.every(v => finite(v) && v > 0))) throw Error('A drawing space is [width, height].');
    if (clip !== undefined && !(Array.isArray(clip) && clip.length === 4 && clip.every(finite))) throw Error('A clip is [x, y, width, height].');
    if (!Array.isArray(items) || items.length > LIMITS.items) throw Error(`Draw up to ${LIMITS.items} paths and texts on a panel.`);
    let texts = 0;
    for (const item of items) {
      if (!item || typeof item !== 'object' || typeof item.cls !== 'string' || !CLASSES.test(item.cls)
          || item.group !== undefined && (typeof item.group !== 'string' || !CLASSES.test(item.group)))
        throw Error('Each path or text names its classes.');
      if ('d' in item) {
        if (typeof item.d !== 'string' || !PATH.test(item.d)) throw Error('A path is moves, lines, arcs and closes only.');
        chars += item.d.length;
      } else if (typeof item.text !== 'string' || item.text.length > LIMITS.text || !finite(item.x) || !finite(item.y)
          || !['start', 'middle', 'end'].includes(item.anchor ?? 'start') || ++texts > LIMITS.texts)
        throw Error(`A text is at most ${LIMITS.text} characters at a point.`);
    }
    if (chars > LIMITS.chars) throw Error('The paths are too long to draw at once.');
    return {canvas, size, clip, items};
  });
}

/* How the page's styles draw an item of these classes: read once per call from a probe in the canvas's own place. */
function styles(parent) {
  const known = new Map(), ns = 'http://www.w3.org/2000/svg';
  return (group, cls, text) => {
    const key = (group || '') + '|' + cls + '|' + (text ? 't' : 'p');
    if (known.has(key)) return known.get(key);
    const svg = document.createElementNS(ns, 'svg'), g = document.createElementNS(ns, 'g'), shape = document.createElementNS(ns, text ? 'text' : 'path');
    svg.setAttribute('class', 'pc-chart-svg'); svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
    svg.style.position = 'absolute'; svg.style.visibility = 'hidden';
    if (group) g.setAttribute('class', group);
    shape.setAttribute('class', cls); g.append(shape); svg.append(g); parent.append(svg);
    const c = getComputedStyle(shape), number = (value, fallback) => { const n = parseFloat(value); return Number.isFinite(n) ? n : fallback; };
    const style = {fill: c.fill, stroke: c.stroke, width: number(c.strokeWidth, 1), opacity: number(c.opacity, 1),
      fillOpacity: number(c.fillOpacity, 1), strokeOpacity: number(c.strokeOpacity, 1),
      dash: c.strokeDasharray && c.strokeDasharray !== 'none' ? c.strokeDasharray.split(/[\s,]+/).map(Number).filter(Number.isFinite) : [],
      font: `${c.fontWeight} ${c.fontSize} ${c.fontFamily}`, join: c.strokeLinejoin, cap: c.strokeLinecap};
    svg.remove(); known.set(key, style); return style;
  };
}
const painted = value => value && value !== 'none' && !/^rgba\(.*,\s*0\)$/.test(value);

/** Draws the frames; {drawn}: how many panels. */
export function drawPaths(frames, canvasOf = element => element) {
  const shown = checked(frames, canvasOf);
  for (const {canvas, size, clip, items} of shown) {
    const ratio = Math.min(4, Math.max(1, Number(globalThis.devicePixelRatio) || 1));
    const cssWidth = canvas.clientWidth || size[0], cssHeight = canvas.clientHeight || size[1];
    let width = Math.max(1, Math.round(cssWidth * ratio)), height = Math.max(1, Math.round(cssHeight * ratio));
    if (width * height > LIMITS.canvasPixels) { const k = Math.sqrt(LIMITS.canvasPixels / (width * height)); width = Math.floor(width * k); height = Math.floor(height * k); }
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    const ctx = canvas.getContext('2d'), style = styles(canvas.parentNode || canvas);
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, width, height);
    ctx.setTransform(width / size[0], 0, 0, height / size[1], 0, 0);  // the panel's SVG units, scaled as the SVG is
    ctx.save();
    if (clip) { ctx.beginPath(); ctx.rect(...clip); ctx.clip(); }
    for (const item of items) {
      const s = style(item.group, item.cls, !('d' in item));
      if ('d' in item) {
        const path = new Path2D(item.d);
        if (painted(s.fill)) { ctx.globalAlpha = s.opacity * s.fillOpacity; ctx.fillStyle = s.fill; ctx.fill(path); }
        if (painted(s.stroke) && s.width > 0) {
          ctx.globalAlpha = s.opacity * s.strokeOpacity; ctx.strokeStyle = s.stroke; ctx.lineWidth = s.width; ctx.setLineDash(s.dash);
          ctx.lineJoin = ['round', 'bevel', 'miter'].includes(s.join) ? s.join : 'miter'; ctx.lineCap = ['round', 'square', 'butt'].includes(s.cap) ? s.cap : 'butt';
          ctx.stroke(path);
        }
      } else if (painted(s.fill)) {
        ctx.globalAlpha = s.opacity * s.fillOpacity; ctx.fillStyle = s.fill; ctx.font = s.font;
        ctx.textAlign = item.anchor === 'middle' ? 'center' : item.anchor === 'end' ? 'right' : 'left'; ctx.fillText(item.text, item.x, item.y);
      }
    }
    ctx.restore(); ctx.globalAlpha = 1; ctx.setLineDash([]);
  }
  return {drawn: shown.length};
}
