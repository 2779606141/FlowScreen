'use strict';
// Coordinates, pointer capture and wheel zoom for the active layout.
function layerRect(k, spec) {
  const l = spec.layers[k],
    w = l.size;
  let ratio = 0.4;
  if (k === 'media')
    return {
      left: ((100 - w) * l.x) / 100,
      top: ((100 - spec.height) * l.y) / 100,
      width: w,
      height: spec.height,
    };
  if (k === 'multi' || k === 'disc' || k === 'aura') ratio = 1;
  if (k === 'songProgress') {
    const wide = l.look === 'vertical' ? w * 0.045 : w,
      high = l.look === 'bar' ? w * 0.045 : w;
    return {
      left: ((100 - wide) * l.x) / 100,
      top: ((100 - high) * l.y) / 100,
      width: wide,
      height: high,
    };
  }
  if (k === 'spectrum') ratio = 0.18;
  if (['songTitle', 'songArtist'].includes(k)) ratio = 0.12;
  if (k === 'songTime') ratio = Math.max(0.16, 18 / (w * 4.8));
  if (k === 'lyrics')
    ratio =
      { single: 1, three: 3, five: 5 }[l.look] * Math.max((0.078 * l.scale) / 100, 12 / (w * 4.8));
  if (k === 'clock') ratio = l.look === 'badge' ? 53 / 122 : 0.3;
  if (k === 'date') ratio = 96 / 360;
  if (k === 'cpu' || k === 'gpu')
    ratio = l.look === 'badge' ? 43 / 106 : 128 / (['bar', 'steps'].includes(l.look) ? 184 : 132);
  const h = w * ratio;
  return { left: ((100 - w) * l.x) / 100, top: ((100 - h) * l.y) / 100, width: w, height: h };
}
function minZoom(spec) {
  if (spec.fit === 'contain') return 100;
  const aspect =
    state.aspect[spec.source] ||
    state.videoAspects?.[spec.source] ||
    (isScene(spec.source) ? 16 / 9 : 0);
  if (!aspect) return 1;
  const ratio = (aspect * Math.round(4.8 * spec.height)) / Math.round(4.8 * spec.layers.media.size);
  return Math.max(1, Math.floor(100 * Math.min(ratio, 1 / ratio) + 1e-7));
}
function initCanvasGestures() {
  const frame = $('layoutFrame');
  frame.onerror = () => {
    if (frame.hasAttribute('src')) frame.removeAttribute('src');
  };
  frame.onpointerdown = (e) => {
    if (!editing() || !e.isPrimary || e.button !== 0) return;
    const s = layoutSpec(),
      bounds = frame.getBoundingClientRect();
    const x = ((e.clientX - bounds.left) * 100) / bounds.width,
      y = ((e.clientY - bounds.top) * 100) / bounds.height;
    const hit = s.order
      .slice()
      .reverse()
      .find((k) => {
        const r = layerRect(k, s);
        if (k === 'songProgress' && s.layers[k].look === 'ring') {
          const disc = s.layers.disc,
            dx = Math.abs(x - r.left - r.width / 2),
            dy = Math.abs(y - r.top - r.height / 2);
          if (disc.on && ['square', 'rounded'].includes(disc.look)) {
            const radius = r.width * (disc.look === 'rounded' ? 0.16 : 0.015);
            const corner = r.width * 0.48 - radius;
            const a = dx - corner,
              b = dy - corner;
            const distance =
              Math.hypot(Math.max(a, 0), Math.max(b, 0)) + Math.min(Math.max(a, b), 0) - radius;
            if (Math.abs(distance) > Math.max(1.1, r.width * 0.03)) return false;
          } else if (Math.abs(Math.hypot(dx, dy) - r.width * 0.47) > Math.max(2, r.width * 0.05))
            return false;
        }
        return (
          s.layers[k].on &&
          x >= r.left &&
          y >= r.top &&
          x <= r.left + r.width &&
          y <= r.top + r.height
        );
      });
    if (!hit) return;
    if (hit !== layerKey) layerSelect(hit);
    frame.setPointerCapture(e.pointerId);
    layerDrag = {
      key: hit,
      page: selected,
      id: e.pointerId,
      s,
      x: e.clientX,
      y: e.clientY,
      rect: layerRect(hit, s),
      width: bounds.width,
      crop: layoutCrop(),
    };
    undoStamp = 0;
  };
  const limit = (v) => Math.min(100, Math.max(0, Math.round(v)));
  frame.onpointermove = frame.onpointerup = (e) => {
    const d = layerDrag;
    if (!d || d.id !== e.pointerId || d.page !== selected || d.key !== layerKey) return;
    if (e.type === 'pointerup') layerDrag = null;
    else if (performance.now() - layerLast < 70) return;
    const dx = ((e.clientX - d.x) * 100) / d.width,
      dy = ((e.clientY - d.y) * 100) / d.width;
    const old = d.s.layers[d.key],
      r = d.rect;
    const pos = (v, delta, size) => (size >= 100 ? v : limit(v + (delta * 100) / (100 - size)));
    // In contain mode unused space moves in the same direction as the pointer.
    const ratio =
      ((state.aspect[d.s.source] || state.videoAspects?.[d.s.source] || 16 / 9) *
        Math.round(4.8 * d.s.height)) /
      Math.round(4.8 * d.s.layers.media.size);
    const scale = Math.max(
      Math.min(1, 1 / ratio),
      ((d.s.fit === 'cover' ? Math.max(1, 1 / ratio) : Math.min(1, 1 / ratio)) * d.s.zoom) / 100,
    );
    const pan = (v, delta, span) => (Math.abs(span) < 0.1 ? v : limit(v + (delta * 100) / span));
    const next = d.crop
      ? {
          panX: pan(d.s.panX, dx, r.width * (1 - scale * ratio)),
          panY: pan(d.s.panY, dy, r.height * (1 - scale)),
        }
      : { x: pos(old.x, dx, r.width), y: pos(old.y, dy, r.height) };
    const current = layoutSpec();
    if (equal(next, d.crop ? current : current.layers[d.key])) return;
    layerLast = performance.now();
    modifyLayer((s, l) => Object.assign(d.crop ? s : l, next), d.key + 'drag');
  };
  frame.onlostpointercapture = () => (layerDrag = null);
  frame.addEventListener(
    'wheel',
    (e) => {
      if (!layerKey || !editing() || e.ctrlKey || !e.deltaY) return;
      e.preventDefault();
      const delta = Math.sign(e.deltaY);
      modifyLayer((s, l) => {
        if (layoutCrop())
          s.zoom = Math.max(minZoom(s), Math.min(400, Math.max(minZoom(s), s.zoom) - delta * 5));
        else if (layerKey === 'media') {
          const factor = Math.max(
            2 / l.size,
            2 / s.height,
            Math.min(100 / l.size, 100 / s.height, 1 - delta * 0.04),
          );
          l.size = Math.round(l.size * factor);
          s.height = Math.round(s.height * factor);
        } else l.size = Math.max(20, Math.min(100, l.size - delta * 2));
      }, layerKey + 'wheel');
    },
    { passive: false },
  );
}
