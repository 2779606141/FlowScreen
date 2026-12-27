'use strict';
const layerPanel = (() => {
  let fieldSignature = '';
  const musicLooks = {
    lyrics: { single: '单行', three: '三行滚动', five: '五行滚动' },
    aura: { flow: '随封面流动', still: '静态取色' },
    disc: { vinyl: '旋转黑胶', circle: '圆形封面', rounded: '圆角封面', square: '方形封面' },
    songProgress: { ring: '沿封面轮廓', bar: '横向', vertical: '竖向' },
    songTime: { time: '已播 / 总时长', remaining: '剩余时间' },
    spectrum: { mirror: '镜像频谱', bars: '频谱柱', wave: '波点' },
    songTitle: { scroll: '超长滚动', clip: '固定' },
    songArtist: { scroll: '超长滚动', clip: '固定' },
  };
  const layerFonts = { wide: '宽体', electro: '电子', segment: '数码管' };
  const layerColors = { white: '纯白', ice: '冰蓝', mint: '薄荷' };
  function fieldValue(id, val) {
    if (id === 'offset')
      return val === 0
        ? '0 秒'
        : (val > 0 ? '早 ' : '晚 ') + (Math.abs(val) / 1000).toFixed(1) + ' 秒';
    return val + '%';
  }
  function progressPositions(spec) {
    return selected === 'music' && !spec.layers.lyrics.on
      ? { ring: [50, 9], bar: [50, 60], vertical: [82, 9] }
      : { ring: [50, 6], bar: [50, 46], vertical: [76, 6] };
  }
  function resetLayerValue(id, el, apply) {
    const spec = layoutSpec(),
      layer = spec.layers[layerKey];
    if (!layer || state.mode !== selected || !state.layoutDefaults) return;
    const base = state.layoutDefaults;
    let value = base.layers[layerKey]?.[id] ?? base[id];
    if (layerKey.startsWith('sensor_'))
      value = {
        x: 50,
        y: 50,
        size: 38,
        opacity: 100,
        shade: 65,
        ink: 'white',
        digits: 'auto',
        look: 'stack',
      }[id];
    if (layerKey === 'songProgress') {
      if (layer.look === 'ring' && spec.layers.disc.on && ['x', 'y', 'size'].includes(id))
        value = discOutline(spec.layers.disc)[id];
      else if (id === 'x' || id === 'y')
        value = progressPositions(spec)[layer.look][id === 'x' ? 0 : 1];
    }
    if (id === 'source') value = layerMedia()[selected] ? selected : el.dataset.initial;
    if (id === 'ink' && value === 'auto' && layer.look === 'badge') value = 'white';
    if (id === 'height') value = 100;
    if (value === undefined) return;
    el.value = String(value);
    apply(true, true);
  }
  function layerInput(id, label, value, options, min = 0, max = 100) {
    const row = document.createElement('label');
    row.className = 'field';
    row.textContent = label;
    const el = document.createElement(options ? 'select' : 'input');
    el.id = 'layer-' + id;
    if (id === 'source') el.dataset.initial = value;
    row.append(el);
    if (options) {
      for (const [k, title] of Object.entries(options)) el.add(new Option(title, k));
    } else {
      el.type = 'range';
      el.min = min;
      el.max = max;
      if (id === 'offset') el.step = 100;
      row.append(document.createElement('output'));
    }
    const apply = (finish, reset = false) => {
      if (!finish && performance.now() - layerLast < 70) return;
      const val = options
        ? typeof value === 'boolean'
          ? el.value === 'true'
          : el.value
        : +el.value;
      const field = Object.hasOwn(layoutSpec().layers[layerKey], id) ? layerKey : null;
      if ((field ? layoutSpec().layers[field] : layoutSpec())[id] === val) return;
      layerLast = performance.now();
      modifyLayer(
        (s, l) => {
          if (layerKey === 'songProgress' && id === 'look') {
            const pos = progressPositions(s);
            const [x, y] = pos[l.look],
              outline = discOutline(s.layers.disc);
            if ((l.look === 'ring' && equal(outline, l)) || (l.x === x && l.y === y)) {
              if (val === 'ring' && s.layers.disc.on) Object.assign(l, outline);
              else [l.x, l.y] = pos[val];
            }
          }
          (field ? l : s)[id] = val;
          if (layerKey === 'media' && (id === 'height' || id === 'size'))
            s.zoom = Math.max(minZoom(s), s.zoom);
          if (!reset && id === 'source') Object.assign(s, { panX: 50, panY: 50, zoom: 100 });
          if (id === 'look' && val === 'badge' && l.ink === 'auto') l.ink = 'white';
          if (id === 'look' && layerKey === 'clock' && val === 'badge' && l.size > 55)
            Object.assign(l, { size: 27, shade: 55 });
        },
        options || reset ? null : layerKey + id,
      );
    };
    if (!options)
      el.oninput = () => {
        el.nextElementSibling.value = fieldValue(id, +el.value);
        apply(false);
      };
    el.onchange = () => apply(true);
    $('layerInputs').append(row);
    addFieldReset(row, el.id, label, () => resetLayerValue(id, el, apply));
  }
  function layerFields(spec) {
    const item = spec.layers[layerKey];
    $('layerFields').hidden = !item;
    $('layerBox').hidden = !item || $('layoutFrame').hidden;
    if (!item) return;
    $('lyricTools').hidden = layerKey !== 'lyrics';
    if (layerKey === 'lyrics') {
      $('lyricOnline').checked = state.lyricOnline;
      $('lyricNetease').checked = state.lyricNetease;
      $('lyricNetease').disabled = !state.lyricOnline;
      $('lyricPriority').value = state.lyricPriority;
      $('lyricPriority').disabled = !state.lyricOnline;
      $('lyricPriority').querySelector('[value="netease"]').disabled = !state.lyricNetease;
      $('lyricOrder').hidden = !state.lyricOnline;
      $('lyricOrder').textContent = '联网顺序 · ' + state.lyricOrder.join(' → ');
      $('lyricStatus').textContent = state.lyricStatus;
      $('lyricLoad').disabled = !state.lyricKey;
      $('lyricRetry').disabled = !state.lyricKey;
    }
    $('layerHide').textContent = layerKey.startsWith('sensor_') ? '删除' : '隐藏';
    const rect = layerRect(layerKey, spec);
    for (const [k, v] of Object.entries(rect)) $('layerBox').style[k] = v + '%';
    const focus = layoutCrop();
    $('layerTitle').textContent = layerName(layerKey);
    $('layoutFocus').hidden = layerKey !== 'media';
    frameTools(spec, item);
    $('layerCenter').disabled = focus
      ? spec.panX === 50 && spec.panY === 50
      : item.x === 50 && item.y === 50;
    $('layerCenter').title = focus ? '取景居中' : '水平和垂直位置恢复到 50%';
    [...$('layoutFocus').children].forEach((b, i) => b.setAttribute('aria-pressed', i === +!focus));
    const visible = spec.order.filter((k) => spec.layers[k].on);
    $('layerFront').disabled = layerKey === visible.at(-1);
    $('layerBack').disabled = layerKey === visible[0];
    const sig = [
      selected,
      layerKey,
      item.look,
      focus,
      layerKey === 'media' ? JSON.stringify(layerMedia()) : '',
    ].join('/');
    if (fieldSignature !== sig) {
      fieldSignature = sig;
      $('layerInputs').replaceChildren();
      const input = (id, title, choices, min, max) =>
        layerInput(id, title, item[id] ?? spec[id], choices, min, max);
      if (layerKey === 'media') {
        input('size', '画框宽度', null, 2, 100);
        input('height', '画框高度', null, 2, 100);
      }
      if (focus) {
        input('source', '素材', layerMedia());
        framingButtons();
        input('zoom', '缩放', null, minZoom(spec), 400);
        input('panX', '水平取景');
        input('panY', '垂直取景');
      } else {
        if (item.clear !== undefined)
          input('clear', '卡片背景', { true: '去除暗底', false: '保留原底' });
        if (layerKey === 'multi') input('native', '内置时钟', { true: '跟随场景', false: '隐藏' });
        if (layerKey === 'clock') input('look', '时间样式', { badge: '小号悬浮', ...layerFonts });
        if (layerKey === 'date')
          input('look', '日期格式', { short: '月 / 日', long: '年.月.日', weekday: '星期 + 月日' });
        if (isMusicLayer(layerKey)) input('look', '样式', musicLooks[layerKey]);
        if (layerKey === 'lyrics') {
          input('scale', '字号', null, 70, 145);
          input('offset', '同步微调', null, -10000, 10000);
        }
        if (layerKey.startsWith('sensor_')) {
          sensorLabelField(item);
          input('look', '显示方式', { stack: '名称在上', line: '单行显示', value: '仅数值和单位' });
          input('digits', '小数位数', { auto: '自动', 0: '整数', 1: '1 位', 2: '2 位', 3: '3 位' });
        }
        const gauge = ['cpu', 'gpu'].includes(layerKey);
        if (gauge) {
          input('look', '指示器', {
            badge: '小号悬浮',
            ring: '圆环',
            tick: '刻度环',
            bar: '横向条',
            steps: '分段条',
          });
          if (item.look !== 'badge') {
            input('font', '数字字体', layerFonts);
            input(
              'palette',
              '指示配色',
              Object.fromEntries(Object.entries(palettes).map(([k, v]) => [k, v[0]])),
            );
          }
        }
        if (item.ink)
          input(
            'ink',
            isMusicLayer(layerKey) ? '颜色' : '文字颜色',
            isMusicLayer(layerKey)
              ? { ...layerColors, auto: '封面取色' }
              : gauge && item.look !== 'badge'
                ? { ...layerColors, auto: '随指示器' }
                : layerColors,
          );
        if (layerKey !== 'media')
          input('size', item.look === 'vertical' ? '高度' : '宽度', null, 20, 100);
        input('x', '水平位置');
        input('y', '垂直位置');
        if (item.shade !== undefined) input('shade', '底色浓度');
      }
      input('opacity', '不透明度', null, 5, 100);
    }
    if (focus) {
      const minimum = minZoom(spec);
      $('layer-zoom').min = minimum;
      for (const b of $('frameFit').children) {
        const active =
          b.dataset.fit === 'cover'
            ? spec.fit === 'cover' && spec.zoom === 100
            : spec.zoom <= minimum && (spec.fit === 'contain' || minimum < 100);
        b.setAttribute('aria-pressed', active);
      }
    }
    for (const el of $('layerInputs').querySelectorAll('input,select')) {
      const id = el.id.slice(6);
      const val = id === 'zoom' ? Math.max(minZoom(spec), spec.zoom) : (item[id] ?? spec[id]);
      if (el.type === 'text' && document.activeElement === el) continue;
      if (el.type === 'range' && el.matches(':active')) continue;
      el.value = String(val);
      if (el.type === 'range') {
        el.nextElementSibling.value = fieldValue(id, val);
        el.disabled = (id === 'x' && rect.width === 100) || (id === 'y' && rect.height === 100);
      }
    }
  }
  function framingButtons() {
    const fit = document.createElement('div');
    fit.id = 'frameFit';
    for (const [mode, label] of [
      ['contain', '完整显示'],
      ['cover', '铺满画框'],
    ]) {
      const b = document.createElement('button');
      b.textContent = label;
      b.dataset.fit = mode;
      b.onclick = () =>
        modifyLayer((s) => Object.assign(s, { fit: mode, zoom: 100, panX: 50, panY: 50 }));
      fit.append(b);
    }
    $('layerInputs').append(fit);
  }
  function initFrameTools() {
    const group = $('frameSwatches');
    for (const [name, color] of [
      ['纯黑', '#000000'],
      ['深灰', '#242831'],
      ['靛蓝', '#222454'],
      ['松绿', '#123e3a'],
      ['米白', '#eee9dc'],
    ]) {
      const b = btn(name, 'swatch', '', () => setCanvasColor(color));
      b.style.backgroundColor = color;
      b.dataset.color = color;
      group.append(b);
    }
    const picker = $('canvasColor');
    picker.oninput = () => {
      if (performance.now() - layerLast >= 75) {
        layerLast = performance.now();
        setCanvasColor(picker.value);
      }
    };
    picker.onchange = () => setCanvasColor(picker.value);
    for (const b of $('frameShortcuts').children)
      b.onclick = () => {
        const strip = b.dataset.frame === 'strip';
        modifyLayer((s, l) => {
          Object.assign(l, { size: 100, x: 50, y: 50 });
          Object.assign(s, { height: strip ? 40 : 100, fit: 'cover', zoom: Math.max(100, s.zoom) });
          if (strip) s.background = '#000000';
        });
      };
  }
  function setCanvasColor(color) {
    if (!editing() || layerKey !== 'media' || layoutSpec().background === color) return;
    modifyLayer((s) => (s.background = color), 'canvasColor');
  }
  function frameTools(spec, item) {
    const media = layerKey === 'media';
    $('frameTools').hidden = !media;
    if (!media) return;
    const color = spec.background.toLowerCase();
    for (const b of $('frameSwatches').children)
      b.setAttribute('aria-pressed', b.dataset.color === color);
    if (document.activeElement !== $('canvasColor')) $('canvasColor').value = color;
    $('colorLabel').textContent = color.toUpperCase();
    for (const b of $('frameShortcuts').children) {
      const strip = b.dataset.frame === 'strip';
      b.setAttribute(
        'aria-pressed',
        item.size === 100 && spec.height === (strip ? 40 : 100) && (!strip || item.y === 50),
      );
    }
  }

  return {
    init: initFrameTools,
    render: layerFields,
    reset() {
      fieldSignature = '';
    },
  };
})();
