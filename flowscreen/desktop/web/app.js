'use strict';
const $ = (id) => document.getElementById(id);
const paths = {
  eye: 'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
  eyeOff: 'M3 3l18 18M2 12Q5 7 8 6M12 5Q18 5 22 12l-3 4M16 18Q8 21 2 12',
  folder: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18',
  movie: 'M3 5h18v14H3zM10 9l5 3-5 3z',
  power: 'M12 2v10M6.3 5.6a9 9 0 1 0 11.4 0',
  library: 'M4 4v16M9 4v16M14 5l5-1 3 15-5 1z',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14M12 17h.01',
  tune: 'M3 7h5m4 0h9M3 17h10m4 0h4M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  plus: 'M12 4v16M4 12h16',
  x: 'M6 6l12 12M6 18L18 6',
  check: 'M4 12l5 5L20 6',
  up: 'M5 15l7-7 7 7',
  down: 'M5 9l7 7 7-7',
  left: 'M15 5l-7 7 7 7',
  right: 'M9 5l7 7-7 7',
  undo: 'M3 4v6h6M3 10a9 9 0 1 1 2 8',
  save: 'M5 3h12l4 4v13H3V3h2M7 3v6h10V3M8 20v-7h8v7',
  screen: 'M2 4h20v13H2zM12 17v4M8 21h8',
  trash: 'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',
};
function icon(k) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[k] +
    '"/></svg>'
  );
}
document.querySelectorAll('[data-i]').forEach((e) => (e.innerHTML = icon(e.dataset.i)));

const palettes = {
  heat: ['随温度变化', 'linear-gradient(108deg,#40e9ae,#dce676,#ffb553,#ff525e)'],
  mint: ['薄荷绿', '#56edc0'],
  ice: ['冰蓝 / 淡紫', 'linear-gradient(110deg,#77daff 48%,#958aff 50%)'],
  mono: ['月白', '#f7f9fd'],
  coral: ['蜜桃 / 珊瑚', 'linear-gradient(110deg,#ffaf72 48%,#ff7186 50%)'],
};
let state,
  draft,
  token,
  selected,
  pending = 0,
  notifyTimer,
  lastFace = '',
  lastId = '';
const equal = (a, b) => Object.keys(a).every((k) => a[k] === b[k]);
function notify(text) {
  clearTimeout(notifyTimer);
  $('toast').textContent = text;
  $('toast').hidden = false;
  notifyTimer = setTimeout(() => ($('toast').hidden = true), 2800);
}
function modal(title, html, action, label = '知道了') {
  $('cancelExit').hidden = action !== exitProgram;
  $('modalTitle').textContent = title;
  $('content').innerHTML = html;
  $('ok').textContent = label;
  $('ok').disabled = false;
  $('ok').onclick = async () => {
    if (!action) return $('modal').close();
    $('ok').disabled = true;
    try {
      await action();
    } catch (e) {
      $('modal').close();
      notify(e.message);
    } finally {
      $('ok').disabled = false;
    }
  };
  $('modal').showModal();
}
$('close').onclick = () => $('modal').close();
$('cancelExit').onclick = $('close').onclick;
$('exit').onclick = () =>
  modal(
    '退出 FlowScreen？',
    '<p>退出后，控制台和水冷屏刷新都会停止。已保存的设置和登录自启保持不变。</p><p>只想收起控制台，直接关闭浏览器标签页即可。</p>',
    exitProgram,
    '确认退出',
  );
let exiting = false;
async function exitProgram() {
  if (pending) throw Error('正在保存设置，请稍后再试');
  if (hasDrafts()) throw Error('请先保存或取消标记为草稿的页面');
  exiting = true;
  dashboardApi.invalidate();
  try {
    const response = await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Flow': token },
      body: JSON.stringify({ action: 'exit' }),
    });
    if (!response.ok || !(await response.json()).exiting) throw Error();
  } catch {
    exiting = false;
    throw Error('未能确认退出，请刷新页面或从托盘退出');
  }
  clearInterval(poll);
  $('modal').close();
  $('glass').pause();
  for (const el of document.querySelectorAll('header,main,#alert,#toast')) el.hidden = true;
  $('stopped').hidden = false;
  for (let i = 0; i < 20; i++) {
    await new Promise((resolve) => setTimeout(resolve, 400));
    try {
      const r = await fetch('/api/state', { cache: 'no-store', signal: AbortSignal.timeout(1500) });
      if (r.ok && (await r.json()).token === token) continue;
    } catch {}
    $('stopped').querySelector('h2').textContent = 'FlowScreen 已退出';
    $('stopped').querySelector('p').textContent =
      '可以关闭此标签页。双击控制台快捷方式或 FlowScreen.exe 即可重新启动。';
    return;
  }
  $('stopped').querySelector('h2').textContent = '程序仍在运行';
  $('stopped').querySelector('p').textContent = '请刷新页面重试，或右键托盘图标退出。';
}
$('help').onclick = () =>
  modal(
    '使用说明',
    '<p><b>点选即切换</b><br>点页面名称即可切到水冷屏。勾选框只控制页面是否加入右 Ctrl + ← / → 轮换。轮换中可以拖动排序。</p><p><b>编辑布局</b><br>拖动图层调整位置，滚轮调整大小。编辑时实屏同步预览，切页后回来可继续。保存只更新当前页，取消恢复编辑前的布局。关闭控制台会放弃未保存的草稿。</p><p><b>布局模板</b><br>素材页可套用模板，也可将当前设计保存为模板。模板单独保存，不受取消编辑影响。恢复默认布局后可撤销。</p><p><b>音乐律动</b><br>自动切页开启后会跟随音乐，暂停 4 秒后返回。手动切页优先。频谱来自系统输出，不使用麦克风。</p><b>AI 多任务</b><br>按任务数量分别设置内容、时钟和提醒。绿点表示实屏当前布局。选择数字或预览状态只会更换网页示例，改动会自动保存，并在实屏满足对应任务数量时生效。待处理任务计入总数。点「返回实屏」继续跟随。</p><p><b>实时显示</b><br>保持独立程序和快捷键助手运行即可关闭网页。硬件数据来自 FlowScreen 自带的 LibreHardwareMonitor 采集服务。点「编辑布局」→「添加传感器」多选指标，拖动摆放。可在托盘菜单「硬件传感器」安装或卸载服务。AI 额度取自最近一次本机记录。</p>',
  );
function btn(label, cls, html, click) {
  let b = document.createElement('button');
  b.title = label;
  b.setAttribute('aria-label', label);
  b.className = cls;
  b.innerHTML = html;
  b.onclick = click;
  return b;
}
function addFieldReset(row, key, label, reset) {
  const wrap = document.createElement('div');
  wrap.className = 'resetField';
  const b = btn('重置' + label, 'resetOne', icon('undo'), reset);
  b.type = 'button';
  b.dataset.reset = key;
  row.replaceWith(wrap);
  wrap.append(row, b);
}
function initFieldResets() {
  for (const [key, name] of Object.entries({
    clock: '时间字体',
    size: '时间大小',
    ink: '时间颜色',
    temp: '温度字体',
    scale: '温度大小',
    digits: '数字颜色',
    dial: '指示器',
    palette: '配色',
  })) {
    const row =
      key === 'dial'
        ? $('dial').previousElementSibling
        : key === 'palette'
          ? $('scheme').parentElement
          : $(key).closest('.field');
    addFieldReset(row, key, name, () => edit({ [key]: state.presets[selected][key] }));
  }
  for (const [key, [id]] of Object.entries({ ...wallRanges, size: ['wSize'], ink: ['wInk'] })) {
    const row = $(id).closest('.field');
    addFieldReset(row, id, row.firstChild.textContent, () =>
      editWall({ [key]: wallDefaults[key] }),
    );
  }
  for (const [key, name] of Object.entries(wallWidgets))
    addFieldReset($('pos-' + key).closest('.field'), 'pos-' + key, name + '位置', () =>
      positionWall(key, wallDefaults[key]),
    );
  addFieldReset($('lyricPriority').closest('.field'), 'lyricPriority', '歌词优先顺序', () =>
    post({ action: 'lyricPriority', priority: 'auto' }),
  );
}
function choice(k, v, label, html, color) {
  const b = btn(label, '', html, () => edit({ [k]: v }));
  b.dataset.val = v;
  if (color) b.style.setProperty('--color', color);
  $(k).append(b);
}
for (const k of ['clock', 'temp']) {
  for (const [id, label] of Object.entries({
    wide: 'Flow Wide',
    electro: 'Electrolize',
    segment: 'Segment',
  }))
    $(k).add(new Option(label, id));
  $(k).onchange = () => edit({ [k]: $(k).value });
}
$('digits').onchange = () => edit({ digits: $('digits').value });
for (const [v, t] of [
  [90, '小'],
  [100, '中'],
  [110, '大'],
])
  choice('scale', v, t, t);
for (const [v, t] of [
  [84, '小'],
  [92, '中'],
  [100, '大'],
])
  choice('size', v, t, t);
for (const [v, [label, c]] of Object.entries({
  white: ['纯白', '#fff'],
  ice: ['冰蓝', '#b7e4ff'],
  mint: ['薄荷', '#acf4de'],
}))
  choice('ink', v, label, '', c);
for (const [v, [label, c]] of Object.entries(palettes)) choice('palette', v, label, '', c);
function gauge(k) {
  let art = '';
  if (k === 'ring')
    art =
      '<circle cx="20" cy="20" r="15" stroke="#d6dbea"/><circle cx="20" cy="20" r="15" transform="rotate(-90 20 20)" stroke-dasharray="62 100" stroke-linecap="round"/>';
  if (k === 'tick')
    for (let i = 0; i < 24; i++)
      art +=
        '<path d="M20 3v6" transform="rotate(' +
        i * 15 +
        ' 20 20)" stroke-width="2.4" stroke="' +
        (i < 16 ? 'currentColor' : '#d6dbea') +
        '"/>';
  if (k === 'bar')
    art =
      '<path stroke-linecap="round" stroke-width="5" stroke="#d6dbea" d="M3 20h34"/><path stroke-linecap="round" stroke-width="5" d="M3 20h21"/>';
  if (k === 'steps')
    for (let i = 0; i < 9; i++)
      art +=
        '<path d="M' +
        (4 + i * 4) +
        ' 14v12" stroke-width="2.7" stroke="' +
        (i < 6 ? 'currentColor' : '#d6dbea') +
        '"/>';
  return (
    '<svg viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="3.7">' +
    art +
    '</svg>'
  );
}
for (const [id, name] of Object.entries({
  ring: '圆环',
  tick: '刻度环',
  bar: '横向条',
  steps: '分段条',
}))
  choice('dial', id, name, gauge(id) + name);
function edit(patch) {
  if (!state || !selected) return;
  const id = selected,
    style = { ...draft, ...patch };
  if (equal(style, draft)) return;
  state.styles[id] = style;
  draft = style;
  post({ action: 'appearance', id, style });
}
function styles() {
  const multi = selected === 'multi';
  const movie = !!state.videos?.[selected];
  if (layoutView()) return;
  for (const el of document.querySelectorAll('[data-temperature]')) el.hidden = multi || movie;
  document.body.dataset.page = selected;
  $('scenes').hidden = !multi;
  $('classic').hidden = multi || movie;
  wallView(movie);
  if (!multi || !scenePanel.pinned) {
    $('previewLabel').textContent = '屏幕预览';
    $('backToLive').hidden = true;
  }
  if (multi) scenePanel.render();
  else {
    scenePanel.reset();
  }
  $('face').hidden = multi || movie;
  $('multiFrame').hidden = !multi;
  if (multi || movie) {
    $('strip').hidden = true;
    $('glass').pause();
    $('glass').hidden = true;
  }
  if (movie) return;
  for (const k of ['temp', 'clock', 'digits']) $(k).value = draft[k];
  for (const k of ['ink', 'dial', 'size', 'scale', 'palette'])
    for (const b of $(k).children)
      b.setAttribute('aria-pressed', b.dataset.val === String(draft[k]));
  $('scheme').textContent = palettes[draft.palette][0];
  const face =
    '/face?' +
    new URLSearchParams({ ...draft, v: [Math.floor(Date.now() / 60000), ...(state.temps || [])] });
  if (!multi && face !== lastFace) {
    lastFace = face;
    $('face').src = face;
  }
  $('scope').textContent = '只修改「' + state.pages[selected] + '」 · 自动保存';
  $('reset').disabled = equal(draft, state.presets[selected]);
}
$('reset').onclick = () => edit(state.presets[selected]);
$('copy').onchange = () => {
  const from = $('copy').value;
  $('copy').value = '';
  if (state.aspect?.[selected] && state.aspect?.[from] && state.styles[from])
    edit(state.styles[from]);
};
function video() {
  const v = $('glass');
  if (selected === 'glass' && !inLayout() && !document.hidden && !v.error) {
    v.hidden = false;
    if (v.paused)
      v.play().catch(() => {
        v.hidden = true;
      });
  } else {
    v.pause();
    v.hidden = true;
  }
}
$('musicAuto').onchange = (e) =>
  post(
    { action: 'musicAuto', enabled: e.target.checked },
    e.target.checked ? '音乐自动切页已开启' : '音乐自动切页已关闭',
  );
function render() {
  if (!state) return;
  $('musicAuto').checked = !!state.musicAuto;
  $('musicAuto').disabled = !!pending;
  $('musicHint').textContent = state.musicActive
    ? '已自动切入 · 关闭开关可立即返回'
    : '暂停或停止 4 秒后返回，手动切页优先。';
  pageList.render();
  styles();
  const frame = selected === 'multi' ? $('multiFrame') : $('strip');
  const direct = ['Flow480', 'simulator'].includes(state.online),
    synced = direct && state.generation === state.ack && state.mode === selected && !pending;
  const output = state.panel,
    label = document.querySelector('.resolution');
  const transport = output ? output.driver : 'USB 直连';
  label.textContent = output ? output.width + ' × ' + output.height : '480 × 480';
  label.title = output
    ? output.model +
      ' · ' +
      transport +
      ' · 旋转 ' +
      output.rotation +
      '°' +
      (output.width !== output.height ? ' · 实屏自动重排，编辑区为方形基准画布' : '')
    : '编辑画布';
  $('status').title = label.title;
  $('title').textContent = state.pages[selected];
  if (inLayout() && selected === 'multi' && !editing() && scenePanel.pinned) return;
  if (inLayout() || state.videos?.[selected]) {
    $('status').classList.toggle('on', synced);
    $('status').textContent = state.sleeping
      ? '实屏已熄屏'
      : direct
        ? (state.online === 'simulator' ? '本机预览' : transport) +
          (editing() ? ' · 实时预览' : inLayout() ? '' : ' · 全屏视频')
        : '实屏未连接';
    $('sync').classList.toggle('ok', synced);
    $('sync').textContent = pending
      ? editing()
        ? '正在同步…'
        : '正在保存…'
      : state.sleeping
        ? '亮屏后恢复播放'
        : synced
          ? state.online === 'simulator'
            ? '本机预览已更新'
            : '已发送到水冷屏'
          : '等待画面…';
    $('hint').textContent =
      (isLocal(selected) ? '本地视频' : 'Wallpaper Engine') + ' · 拖动取景 · 滚轮缩放';
    if (inLayout()) $('hint').textContent = layoutHint();
    if (editing() && !pending && !state.sleeping && synced)
      $('sync').textContent = '实时预览 · 尚未保存';
    if (inLayout() && layoutSpec().layers.spectrum?.on && state.audioUnavailable)
      $('hint').textContent = '无法读取默认音频输出，正在重试…';
    const cache = state.videoCache;
    if (cache)
      $('hint').textContent +=
        ' · 视频缓存共 ' +
        (cache.used / 1048576).toFixed(1) +
        ' / ' +
        cache.limit / 1048576 +
        ' MiB';
    lastId = '';
    return;
  }
  if (selected === 'multi' && scenePanel.pinned) {
    $('status').classList.toggle('on', direct && !state.error);
    $('status').textContent = state.sleeping
      ? 'Flow480 · 已熄屏'
      : direct
        ? (state.online === 'simulator' ? '本机预览 · ' : transport + ' · ') +
          state.pages[state.mode]
        : '独立程序未连接';
    scenePanel.preview();
    return;
  }
  if (state.sleeping) {
    $('status').classList.remove('on');
    $('status').textContent = 'Flow480 · 已熄屏';
    $('sync').classList.remove('ok');
    $('sync').textContent = pending ? '正在保存…' : '亮屏后自动更新';
    $('hint').textContent = '水冷屏已暂停刷新，当前为示例预览';
    $('glass').pause();
    $('glass').hidden = true;
    const sleepId = 'sleep-' + selected + (selected === 'multi' ? state.generation : '');
    if (lastId !== sleepId) {
      lastId = sleepId;
      frame.hidden = false;
      frame.src = selected === 'multi' ? '/multi.png' : '/strip?id=' + encodeURIComponent(selected);
    }
    return;
  }
  $('status').classList.toggle('on', direct && !state.error);
  $('status').textContent = direct
    ? (state.online === 'simulator' ? '本机预览 · ' : transport + ' · ') + state.pages[state.mode]
    : '独立程序未连接';
  $('sync').classList.toggle('ok', synced);
  $('sync').innerHTML =
    icon(synced ? 'check' : 'screen') +
    (pending
      ? '正在保存…'
      : synced
        ? state.online === 'simulator'
          ? '本机预览已更新'
          : '已发送到水冷屏'
        : direct
          ? '已保存，等待发送…'
          : '已保存到本机');
  $('hint').textContent = direct
    ? '点击页面即可切换，外观随页面一起变化'
    : '当前为示例预览，独立版连接后生效';
  if (selected === 'multi' && synced && !state.demo)
    $('hint').textContent = '任务自动排版 · 周额度取自最近一次本机记录';
  if (state.online === 'simulator')
    $('hint').textContent = '本机预览 · 未连接 USB' + (state.demo ? ' · AI 使用示例数据' : '');
  if (state.standalone)
    $('hint').textContent +=
      state.online === 'simulator'
        ? '。右键托盘里的 FlowScreen 图标可连接实屏、设置 Codex 或退出。'
        : ' 右键托盘图标可切回预览或退出。';
  if (state.demo && selected === 'multi')
    $('hint').textContent = 'AI 示例数据 · 未启用本地对话读取';
  const live = synced && selected !== 'glass';
  if (direct && !synced && selected !== 'glass') {
    if (!lastId.startsWith(selected + '&')) {
      frame.hidden = true;
      lastId = '';
      video();
    }
    return;
  }
  const id =
    selected +
    (live
      ? '&generation=' + state.generation + '&v=' + state.stamp
      : selected === 'multi'
        ? '&v=' + state.generation
        : '');
  if (lastId !== id && (!pending || !lastId.startsWith(selected + '&'))) {
    lastId = id;
    frame.hidden = false;
    frame.src = selected === 'multi' ? '/multi.png?id=' + id : '/strip?id=' + id;
    video();
  }
  if (selected === 'glass' && !$('glass').paused && !$('glass').error) $('strip').hidden = true;
}
$('glass').onplaying = () => {
  if (selected === 'glass') $('strip').hidden = true;
};
$('glass').onerror = () => {
  $('strip').hidden = false;
  $('glass').hidden = true;
};
function warning(msg) {
  $('alert').textContent = msg;
  $('alert').hidden = !msg;
}
$('popDisplay').onclick = () =>
  window.open('/display', 'FlowScreenDisplay', 'popup,width=670,height=600');
document.addEventListener('visibilitychange', () => {
  if (!exiting) {
    video();
    refresh();
  }
});
pageList.init();
scenePanel.init();
initImport();
initLayout();
initWall();
initFieldResets();
refresh();
const poll = setInterval(refresh, 650);
