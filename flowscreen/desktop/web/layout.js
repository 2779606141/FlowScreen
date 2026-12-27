'use strict';
// A tab owns its drafts across page switches. Only Save commits a layout.
const isMusicLayer = (key) => state.musicLayers.includes(key);
const layoutHistory = new Map(),
  editor = crypto.randomUUID();
const editing = () => state?.layoutEditors?.[selected] === editor;
const hasDrafts = () => Object.values(state?.layoutEditors || {}).includes(editor);
let layerPage = '',
  layerKey = '',
  layerMode = 'crop',
  layerDrag = null,
  layerLast = 0,
  listSignature = '',
  undoStamp = 0;
const layoutSpec = () => state?.layouts?.[selected];
const inLayout = () => !!layoutSpec()?.enabled;
const layerPrimary = () =>
  selected === 'music'
    ? 'disc'
    : selected.startsWith('u') || selected.startsWith('v')
      ? 'media'
      : selected;
const layerMedia = () =>
  Object.fromEntries(
    Object.entries(state.pages).filter(([k]) => k.startsWith('u') || k.startsWith('v')),
  );
const layerName = (k) =>
  k.startsWith('sensor_')
    ? layoutSpec().layers[k].label
    : k === 'media'
      ? layoutSpec().source.startsWith('u')
        ? '图片'
        : isScene(layoutSpec().source)
          ? '场景'
          : '视频'
      : state.layerLabels[k];
const layoutCrop = () => layerKey === 'media' && layerMode === 'crop';
function layoutHint() {
  if (!editing())
    return state.layoutEditors[selected]
      ? '其他窗口正在编辑此页'
      : '点击「编辑布局」调整画面和组件';
  if (state.sleeping) return '实屏已熄屏，保存后亮屏生效';
  if (!layerKey) return '点「添加组件」选择内容';
  return layoutCrop()
    ? '拖动取景 · 滚轮缩放 · 选「移动画框」改变位置'
    : '点选图层并拖动 · 滚轮调整大小';
}
function rememberLayout(field) {
  const stack = layoutHistory.get(selected) || [],
    now = performance.now();
  if (!field || stack.at(-1)?.field !== field || now - undoStamp > 550) {
    stack.push({ field, spec: structuredClone(layoutSpec()) });
    if (stack.length > 24) stack.shift();
  }
  undoStamp = now;
  layoutHistory.set(selected, stack);
}
function previewLayout(spec) {
  state.layouts[selected] = spec;
  return post({ action: 'layout', editor, id: selected, spec });
}
// Keep a standard outline paired with the cover. Once moved or resized
// independently, the progress layer retains the user's own geometry.
function discOutline(disc) {
  const size = Math.min(100, disc.size + 4);
  const axis = (v) =>
    size === 100
      ? 50
      : Math.max(0, Math.min(100, Math.round((v * (100 - disc.size) - 200) / (100 - size))));
  return { x: axis(disc.x), y: axis(disc.y), size };
}
function modifyLayer(edit, field) {
  if (!editing()) return;
  rememberLayout(field);
  const spec = structuredClone(layoutSpec());
  const { disc, songProgress: progress } = spec.layers;
  const paired =
    layerKey === 'disc' && progress.look === 'ring' && equal(discOutline(disc), progress);
  edit(spec, spec.layers[layerKey]);
  if (paired && spec.layers.lyrics.on === layoutSpec().layers.lyrics.on)
    Object.assign(progress, discOutline(disc));
  previewLayout(spec);
}
// The two editions exchange only their music geometry. All other component
// switches, text styles, lyric settings and manually added layers stay shared.
function showMusicLayer(spec, key, on) {
  const item = spec.layers[key];
  if (key === 'lyrics' && item.on !== on) {
    for (const [name, other] of Object.entries(spec.musicAlt)) {
      const layer = spec.layers[name];
      for (const prop of Object.keys(other))
        [layer[prop], other[prop]] = [other[prop], layer[prop]];
    }
  }
  item.on = on;
}
function toggleMusic(key, on) {
  if (layoutSpec().layers[key].on === on) return;
  if (on) layerKey = key;
  modifyLayer((s) => showMusicLayer(s, key, on));
}
function layerSelect(key) {
  layerKey = key;
  layerMode = 'crop';
  render();
}
function layoutView() {
  const spec = layoutSpec(),
    active = inLayout(),
    frame = $('layoutFrame');
  const edit = editing(),
    multi = selected === 'multi' && !edit;
  $('layoutOpen').hidden = edit;
  $('layoutOpen').disabled = !!pending;
  $('layoutOpen').textContent = state.layoutEditors[selected] && !edit ? '接手编辑' : '编辑布局';
  $('editActions').hidden = !edit;
  $('layoutSave').disabled = $('layoutCancel').disabled = !!pending;
  $('layoutPane').hidden = !edit;
  $('priorLayout').hidden = !state.priorLayouts.includes(selected);
  $('overview').hidden = !active || edit || multi;
  frame.classList.toggle('editable', edit);
  if (!edit) {
    $('layerBox').hidden = true;
    layerDrag = null;
    layerPage = '';
  }
  if (!active) {
    wallStream(frame, null);
    $('layerBox').hidden = true;
    layerPage = '';
    layerDrag = null;
    return false;
  }
  document.body.dataset.page = selected;
  if (edit && layerPage !== selected) {
    layerPage = selected;
    layerKey = layerPrimary();
    layerMode = 'crop';
    layerDrag = null;
  }
  if (!multi) {
    scenePanel.reset();
  }
  $('previewLabel').textContent = edit ? '编辑布局' : '屏幕预览';
  $('glass').pause();
  for (const k of ['face', 'glass', 'strip', 'backToLive', 'multiFrame', 'classic', 'scenes'])
    $(k).hidden = true;
  wallView(false);
  if (multi) {
    $('scenes').hidden = false;
    scenePanel.render();
    if (scenePanel.pinned) {
      wallStream(frame, null);
      $('multiFrame').hidden = false;
      scenePanel.preview();
      return true;
    }
  }
  const show =
    state.mode === selected &&
    !document.hidden &&
    !state.sleeping &&
    !exiting &&
    !$('wallDialog').open;
  wallStream(frame, show ? '/wall/live?id=' + selected : null);
  const visible = spec.order.filter((k) => spec.layers[k].on).reverse();
  if (!edit) {
    if (!multi) editorPanel.overview(spec, visible);
    return true;
  }
  if (!visible.includes(layerKey)) layerKey = visible[0] || '';
  const isMusic = selected === 'music';
  $('musicDesign').hidden = !isMusic;
  if (isMusic) {
    const player = { qq: 'QQ 音乐', netease: '网易云音乐' }[state.musicPlayer];
    $('musicPlayer').textContent = state.lyricKey
      ? (player || '其他播放器') + (state.musicPlaying ? ' · 播放中' : ' · 已暂停')
      : '等待播放';
    for (const b of $('musicStyles').children)
      b.setAttribute('aria-pressed', (b.dataset.lyrics === 'on') === spec.layers.lyrics.on);
  }
  templatePanel.render(spec);
  $('layoutUndo').disabled = !layoutHistory.get(selected)?.length;
  const sig = JSON.stringify([
    selected,
    visible,
    visible.map(layerName),
    layerKey,
    state.pages,
    spec.source,
  ]);
  if (sig !== listSignature) {
    listSignature = sig;
    $('layerList').replaceChildren();
    const keys = isMusic
      ? spec.order.filter((k) => spec.layers[k].on || isMusicLayer(k)).reverse()
      : visible;
    for (const k of keys) {
      const b = document.createElement('button'),
        on = spec.layers[k].on;
      b.textContent = layerName(k);
      b.dataset.layer = k;
      b.setAttribute('aria-pressed', k === layerKey);
      b.onclick = () => (on ? layerSelect(k) : toggleMusic(k, true));
      if (isMusic && isMusicLayer(k)) {
        const row = document.createElement('div'),
          toggle = document.createElement('button');
        row.className = 'musicLayer';
        row.dataset.visible = on;
        toggle.dataset.toggle = k;
        toggle.innerHTML = icon(on ? 'eye' : 'eyeOff');
        toggle.title = (on ? '隐藏' : '显示') + layerName(k);
        toggle.setAttribute('aria-label', toggle.title);
        toggle.onclick = () => toggleMusic(k, !on);
        row.append(b, toggle);
        $('layerList').append(row);
      } else $('layerList').append(b);
    }
    const add = $('layerAdd');
    add.replaceChildren(new Option('＋ 添加组件', ''));
    const musicGroup = document.createElement('optgroup');
    musicGroup.label = '音乐组件';
    for (const k of spec.order)
      if (k !== 'media' && !spec.layers[k].on) {
        const option = new Option(layerName(k), k);
        if (isMusicLayer(k)) musicGroup.append(option);
        else add.add(option);
      }
    if (musicGroup.children.length) add.insertBefore(musicGroup, add.children[1] || null);
    if (!spec.layers.media.on) {
      const group = document.createElement('optgroup');
      group.label = '页面库素材';
      for (const [id, name] of Object.entries(layerMedia())) group.append(new Option(name, id));
      if (group.children.length) add.append(group);
    }
    add.disabled = add.options.length === 1;
  }
  $('layoutNote').textContent = isMusic
    ? '点眼睛显隐 · 两版分别保存位置和大小'
    : state.legacy?.includes(spec.source)
      ? '旧图片只保留了中间区域。重新导入原图即可重新取景。'
      : visible.length
        ? '图层从前到后排列 · 点击名称编辑'
        : '暂无可见图层，添加组件即可显示。';
  layerPanel.render(spec);
  return true;
}
function moveLayer(s, k, front) {
  s.order = s.order.filter((x) => x !== k);
  if (front) s.order.push(k);
  else s.order.unshift(k);
}
function initLayout() {
  templatePanel.init();
  layerPanel.init();
  initSensors();
  for (const b of $('musicStyles').children)
    b.onclick = () => toggleMusic('lyrics', b.dataset.lyrics === 'on');
  $('lyricPriority').onchange = (e) => post({ action: 'lyricPriority', priority: e.target.value });
  $('lyricNetease').onchange = (e) => post({ action: 'lyricNetease', enabled: e.target.checked });
  $('lyricOnline').onchange = (e) => post({ action: 'lyricOnline', enabled: e.target.checked });
  $('lyricRetry').onclick = () => post({ action: 'lyricRetry' });
  $('lyricLoad').onclick = () => {
    $('lyricFile').dataset.song = state.lyricKey;
    $('lyricFile').click();
  };
  $('lyricFile').onchange = (e) => {
    const file = e.target.files[0],
      key = e.target.dataset.song;
    e.target.value = '';
    if (!file) return;
    if (file.size > 524288) return notify('请选择不超过 512 KB 的 LRC 文件');
    const reader = new FileReader();
    reader.onload = () =>
      post(
        { action: 'lyricFile', key, content: reader.result.split(',')[1] },
        '已为当前歌曲保存本地歌词',
      );
    reader.onerror = () => notify('歌词文件读取失败');
    reader.readAsDataURL(file);
  };
  editorPanel.init();
  $('layoutUndo').onclick = () => {
    const item = layoutHistory.get(selected)?.pop();
    if (item) {
      undoStamp = 0;
      previewLayout(item.spec);
    }
  };
  $('layerAdd').onchange = (e) => {
    const key = e.target.value;
    e.target.value = '';
    if (!key) return;
    if (selected === 'music' && isMusicLayer(key)) {
      toggleMusic(key, true);
      return;
    }
    const media = !!layerMedia()[key];
    layerKey = media ? 'media' : key;
    layerMode = 'crop';
    modifyLayer((s, l) => {
      l.on = true;
      if (media && s.source !== key)
        Object.assign(s, { source: key, height: 100, panX: 50, panY: 50, zoom: 100 });
      if (media) s.layers.aura.on = false;
      if (key === 'aura' && s.layers.media.on) l.opacity = 45;
      moveLayer(s, layerKey, !media && (key !== 'aura' || s.layers.media.on));
    });
  };
  $('layerHide').onclick = () =>
    modifyLayer((s, l) => {
      if (layerKey.startsWith('sensor_')) {
        delete s.layers[layerKey];
        s.order = s.order.filter((k) => k !== layerKey);
      } else if (selected === 'music' && isMusicLayer(layerKey)) showMusicLayer(s, layerKey, false);
      else l.on = false;
    });
  $('layerCenter').onclick = () =>
    modifyLayer((s, l) => {
      if (layoutCrop()) Object.assign(s, { panX: 50, panY: 50 });
      else Object.assign(l, { x: 50, y: 50 });
    });
  $('layerFront').onclick = () => modifyLayer((s) => moveLayer(s, layerKey, true));
  $('layerBack').onclick = () => modifyLayer((s) => moveLayer(s, layerKey, false));
  [...$('layoutFocus').children].forEach(
    (b, i) =>
      (b.onclick = () => {
        layerMode = i ? 'move' : 'crop';
        render();
      }),
  );
  initCanvasGestures();
}
