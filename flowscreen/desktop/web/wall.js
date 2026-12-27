'use strict';
const wallDefaults = {
  x: 50,
  y: 50,
  zoom: 100,
  shade: 60,
  clock: 1,
  cpu: 6,
  gpu: 8,
  size: 100,
  ink: 'white',
};
const wallSlots = [
  '左上',
  '顶部居中',
  '右上',
  '左侧居中',
  '正中',
  '右侧居中',
  '左下',
  '底部居中',
  '右下',
];
const wallWidgets = { clock: '时间', cpu: 'CPU 温度', gpu: 'GPU 温度' };
const wallRanges = {
  zoom: ['wZoom', 'wRatio'],
  x: ['wX', 'wLeft'],
  y: ['wY', 'wTop'],
  shade: ['wShade', 'wPercent'],
};
let wallRows = [],
  wallChoice = null,
  wallRequest = 0,
  wallDrag = null,
  wallLast = 0;
let previousJob = '',
  addingWall = false;
const isScene = (id) => id?.startsWith('vs');
const isLocal = (id) => id?.startsWith('vl');
const loopRevision = (id) => state.loops?.[id]?.revision || '';
function updateLength() {
  const key = wallChoice?.id;
  if (!isScene(key)) return;
  const input = $('loopSeconds'),
    n = input.valueAsNumber,
    valid = input.validity.valid,
    job = state.conversion || {};
  const added = !!state.videos[key],
    busy = !!job.busy;
  input.disabled = busy;
  for (const btn of $('loopPresets').children) {
    btn.disabled = busy;
    btn.setAttribute('aria-pressed', +btn.textContent === n);
  }
  $('loopTip').textContent = !valid
    ? '请输入 5～120 的整数。'
    : busy
      ? '可在后台完成转换。'
      : `预计需要约 ${Math.ceil(n * 1.15 + 3)} 秒 · 可输入 5～120 秒`;
  $('recordAgain').hidden = !added;
  $('recordAgain').disabled = busy || !valid || addingWall;
  $('recordAgain').textContent =
    busy && job.id === key ? '重新录制中…' : valid ? `重新录制为 ${n} 秒` : '重新录制';
  if (!added) $('addWall').disabled = busy || !valid || addingWall;
}
const wallStars = new Set();
function wallStream(img, url) {
  if (!url) {
    if (img.hasAttribute('src')) img.removeAttribute('src');
    img.hidden = true;
    return;
  }
  if (img.getAttribute('src') !== url) img.src = url;
  img.hidden = false;
}

let folders = [],
  workshopRows = [],
  workshopInstalled = false,
  source = 'all',
  folderSnapshot = '',
  pollingFolders = false,
  scanning = false;
const pageFor = (r) => r && (state.pages[r.id] ? r.id : state.pages[r.page] ? r.page : null);
const mediaKind = (r) => r.kind || (isScene(r.id) ? 'scene' : 'video');
const kindName = { scene: '场景', image: '图片', video: '视频' };
function assetUrl(r, preview = false) {
  const part = preview ? 'sample' : 'thumb';
  if (r.folder || r.kind === 'image')
    return '/material/' + part + '?id=' + r.id + '&v=' + (r.rev || '');
  const path =
    !preview || (isScene(r.id) && !pageFor(r))
      ? 'thumb'
      : r.id === state.mode && !state.sleeping
        ? 'live'
        : 'sample';
  return '/wall/' + path + '?id=' + r.id + (isScene(r.id) ? '&rev=' + loopRevision(r.id) : '');
}
function sampleWall() {
  const show = wallChoice && $('wallDialog').open && !document.hidden && !$('modal').open;
  $('sampleHint').hidden = !!show;
  wallStream($('sampleImage'), show ? assetUrl(wallChoice, true) : null);
}
function folderStatus(message = '') {
  $('folderStatus').hidden = !message;
  $('folderStatus').textContent = message;
}
function switchSource(id) {
  source = id;
  $('wallSearch').value = '';
  $('wallFilter').value = 'all';
  folderStatus();
  selectWall(null);
  sourceButtons();
  wallList();
  $('wallGrid').scrollTop = 0;
}
function sourceButtons() {
  const nav = $('materialSources'),
    oldScroll = nav.scrollLeft;
  nav.replaceChildren();
  function tab(id, title) {
    const b = btn(title, 'sourceTab', '', () => switchSource(id));
    b.textContent = title;
    b.setAttribute('aria-pressed', source === id);
    nav.append(b);
    return b;
  }
  tab('all', '全部');
  tab('local', '本地导入');
  if (workshopInstalled) tab('steam', 'Wallpaper Engine');
  for (const f of folders) {
    const b = tab(f.id, f.name + ' · ' + f.count);
    b.title = f.name;
    if (f.id === source) {
      const remove = btn('移除文件夹 ' + f.name, 'unlinkFolder', icon('x'), () => {
        modal(
          '移除素材文件夹？',
          '<p>只停止扫描此文件夹，保留原文件和已加入的页面。</p>',
          async () => {
            $('modal').close();
            const res = await post({ action: 'removeFolder', id: f.id });
            if (!res) return folderStatus('无法移除文件夹，请刷新重试。');
            source = 'all';
            scanWall();
          },
          '移除文件夹',
        );
      });
      remove.title = '停止扫描，保留原文件和页面';
      nav.append(remove);
    }
  }
  nav.scrollLeft = oldScroll;
  nav.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  const scene = workshopInstalled && (source === 'all' || source === 'steam');
  $('sceneFilter').hidden = !scene;
  if (!scene && $('wallFilter').value === 'scene') $('wallFilter').value = 'all';
  $('wallSearch').placeholder = scene ? '搜索名称或订阅编号' : '搜索文件名';
}
function filteredRows() {
  const q = $('wallSearch').value.trim().toLowerCase(),
    filter = $('wallFilter').value;
  return wallRows.filter(
    (r) =>
      (source === 'all' || r.origin === source) &&
      (r.name.toLowerCase().includes(q) ||
        (r.origin === 'steam' && r.id.replace(/^vs?/, '').includes(q))) &&
      (filter === 'star'
        ? wallStars.has(r.id)
        : filter === 'added'
          ? !!pageFor(r)
          : filter === 'all' || mediaKind(r) === filter),
  );
}
function wallList() {
  const rows = filteredRows(),
    active = folders.find((f) => f.id === source);
  if (wallChoice && !rows.some((r) => r.id === wallChoice.id)) selectWall(null);
  const warnings = folders
    .filter((f) => f.warning && (source === 'all' || source === f.id))
    .map((f) => f.name + ' · ' + f.warning);
  $('wallCount').textContent =
    '共 ' +
    rows.length +
    ' 项' +
    (active ? ' · 包含子文件夹，自动刷新' : '') +
    (warnings.length ? '　' + warnings.join(' / ') : '');
  const grid = $('wallGrid'),
    scroll = grid.scrollTop;
  grid.replaceChildren();
  if (!rows.length) {
    const empty = document.createElement('div');
    empty.className = 'noMaterials';
    const filtered = $('wallFilter').value !== 'all' || $('wallSearch').value.trim();
    const title = filtered
      ? '没有匹配的素材'
      : source === 'steam'
        ? '还没有已下载的壁纸'
        : active
          ? '未找到支持的图片或视频'
          : '添加你的第一份素材';
    const tip = filtered
      ? '试试其他名称或筛选条件。'
      : source === 'steam'
        ? '请在 Steam 下载订阅后刷新。'
        : active
          ? '支持 JPG、PNG、WebP 和常见视频格式。'
          : '导入单个文件，或添加一个文件夹，自动读取其中的图片和视频。';
    empty.innerHTML = icon('folder') + '<strong>' + title + '</strong><span>' + tip + '</span>';
    grid.append(empty);
  }
  for (const r of rows) {
    const card = document.createElement('div');
    card.className = 'wallCard';
    const pick = btn('预览 ' + r.name, 'wallPick', '<img loading="lazy" alt=""><span></span>', () =>
      selectWall(r),
    );
    pick.dataset.id = r.id;
    pick.setAttribute('aria-pressed', r.id === wallChoice?.id);
    pick.firstChild.src = assetUrl(r);
    pick.lastChild.textContent = r.name;
    pick.title = r.name;
    const star = btn(
      (wallStars.has(r.id) ? '取消收藏 ' : '收藏 ') + r.name,
      'star',
      wallStars.has(r.id) ? '★' : '☆',
      () => {
        if (wallStars.has(r.id)) wallStars.delete(r.id);
        else wallStars.add(r.id);
        try {
          localStorage.setItem('wall-favourites', JSON.stringify([...wallStars]));
        } catch {}
        wallList();
      },
    );
    star.setAttribute('aria-pressed', wallStars.has(r.id));
    card.append(pick, star);
    const flag = document.createElement('small');
    flag.textContent = kindName[mediaKind(r)] + (pageFor(r) ? ' · 已加入' : '');
    card.append(flag);
    grid.append(card);
  }
  grid.scrollTop = scroll;
}
function selectWall(row) {
  const changed = wallChoice?.id !== row?.id;
  wallChoice = row;
  $('sampleName').textContent = row?.name || '';
  const scene = isScene(row?.id),
    job = state.conversion || {},
    image = row?.kind === 'image';
  const added = !!pageFor(row);
  $('loopControls').hidden = !scene;
  const seconds = state.loops?.[row?.id]?.seconds || 5;
  if (scene && (changed || (job.busy && job.id === row.id) || (added && !job.busy)))
    $('loopSeconds').value = job.busy && job.id === row.id ? job.seconds : seconds;
  $('addWall').disabled = !row || addingWall || (!added && scene && job.busy);
  $('addWall').textContent = added
    ? '切换到此页'
    : scene
      ? job.busy && job.id === row.id
        ? '转换中…'
        : '转换并加入页面库'
      : '加入页面库';
  $('wallInfo').textContent = !row
    ? '选择素材后可预览并加入页面库。'
    : scene
      ? added
        ? '当前循环 ' + seconds + ' 秒。重录时保留取景与组件。'
        : '录制时请保持 Wallpaper Engine 运行，生成 1280 × 720 静音循环。'
      : image
        ? added
          ? '已保存本机副本，切换页面后可调整布局。'
          : '保留完整原图，默认铺满、无组件。支持 8 MB、2400 万像素以内的图片。'
        : '默认全屏播放，不叠加组件。请保留原视频位置。';
  $('wallAction').textContent =
    scene && job.id === row.id && job.error
      ? job.error
      : added
        ? '可在页面库中勾选加入轮换。'
        : scene && job.busy
          ? '可关闭窗口，转换会在后台继续。'
          : '预览和添加都不会切换实屏。';
  for (const b of $('wallGrid').querySelectorAll('.wallPick'))
    b.setAttribute('aria-pressed', b.dataset.id === row?.id);
  updateLength();
  sampleWall();
}
function conversionView() {
  const job = state.conversion || {},
    busy = !!job.busy;
  $('wallSummary').textContent = busy ? '转换中' : '图片与视频';
  $('wallJob').hidden = !busy;
  if (busy) {
    $('jobName').textContent = job.title + ' · ' + job.seconds + ' 秒';
    $('jobStage').textContent =
      job.stage + (job.progress != null && job.progress < 100 ? ' · ' + job.progress + '%' : '');
    if (job.progress == null) $('jobBar').removeAttribute('value');
    else $('jobBar').value = job.progress;
  }
  const current = busy ? job.id : '';
  if (current !== previousJob) {
    if (previousJob && !busy && job.id) notify(job.error || '场景已保存 · ' + job.title);
    previousJob = current;
    if ($('wallDialog').open) {
      wallList();
      selectWall(wallChoice);
    }
  }
}

async function scanWall(target, quiet = false) {
  const id = ++wallRequest,
    focus = typeof target === 'string' ? target : wallChoice?.id;
  scanning = true;
  if (!quiet) {
    $('wallGrid').replaceChildren();
    selectWall(null);
    $('wallCount').textContent = '正在读取素材…';
  }
  try {
    const r = await fetch('/api/materials' + (quiet ? '?folders' : ''), {
      headers: { 'X-Flow': token },
    });
    if (!r.ok) throw Error();
    const data = await r.json();
    if (id !== wallRequest) return;
    const snapshot = JSON.stringify([data.folders, data.items, data.links]);
    if (quiet && folderSnapshot === snapshot) return;
    folderSnapshot = snapshot;
    if (!quiet) {
      workshopInstalled = data.installed;
      workshopRows = data.videos.map((r) => ({ ...r, origin: 'steam' }));
    }
    folders = data.folders;
    const files = data.items.map((r) => ({ ...r, origin: r.folder, page: data.links[r.id] }));
    const present = new Set(files.map((r) => r.page));
    const local = Object.keys(state.pages)
      .filter((k) => (k.startsWith('u') || isLocal(k)) && !present.has(k))
      .map((k) => ({
        id: k,
        origin: 'local',
        name: state.pages[k],
        kind: isLocal(k) ? 'video' : 'image',
      }));
    wallRows = [...files, ...local, ...workshopRows];
    if (
      ![
        'all',
        'local',
        ...(workshopInstalled ? ['steam'] : []),
        ...folders.map((f) => f.id),
      ].includes(source)
    )
      source = 'all';
    if (
      typeof target === 'string' &&
      wallRows.some((r) => r.id === target) &&
      !filteredRows().some((r) => r.id === target)
    ) {
      $('wallSearch').value = '';
      $('wallFilter').value = 'all';
      source = 'all';
    }
    sourceButtons();
    wallList();
    const row = filteredRows().find((r) => r.id === focus);
    selectWall(row || null);
    if (row && !quiet)
      $('wallGrid')
        .querySelector('[data-id="' + row.id + '"]')
        ?.scrollIntoView({ block: 'nearest' });
    if (!row && isScene(focus))
      $('wallAction').textContent = '未找到原订阅，重新录制需要先下载场景。';
  } catch {
    if (id === wallRequest) $('wallCount').textContent = '读取失败，请刷新控制台后重试。';
  } finally {
    if (id === wallRequest) scanning = false;
  }
}
async function pickMaterialFolder() {
  const button = $('pickFolder');
  button.disabled = true;
  folderStatus('请在 Windows 窗口选择素材文件夹，包含子文件夹。');
  try {
    const r = await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Flow': token },
      body: JSON.stringify({ action: 'pickFolder' }),
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.error || '无法选择文件夹');
    folderStatus();
    if (!data.result || !$('wallDialog').open) return;
    source = data.result;
    $('wallSearch').value = '';
    $('wallFilter').value = 'all';
    selectWall(null);
    await scanWall();
  } catch (e) {
    folderStatus(e.message);
  } finally {
    button.disabled = false;
  }
}
function editWall(patch, title) {
  const options = state.videos[selected];
  if (!options) return;
  const next = { ...options, ...patch };
  if (equal(next, options) && !title) return;
  state.videos[selected] = next;
  post({ action: 'video', id: selected, options: next, title });
}
function positionWall(key, pos) {
  const o = state.videos[selected],
    patch = { [key]: pos };
  const occupied = Object.keys(wallWidgets).find((k) => k !== key && o[k] === pos);
  if (pos >= 0 && occupied)
    patch[occupied] =
      o[key] >= 0
        ? o[key]
        : wallSlots.findIndex((_, i) => !Object.keys(wallWidgets).some((k) => o[k] === i));
  editWall(patch);
}
function wallView(movie) {
  conversionView();
  $('workshop').disabled = !token;
  $('videoPane').hidden = !movie;
  const show =
    movie &&
    state.mode === selected &&
    !document.hidden &&
    !state.sleeping &&
    !exiting &&
    !$('wallDialog').open;
  const frame = $('wallFrame');
  wallStream(frame, show ? '/wall/live?id=' + selected : null);
  if (!movie) return;
  $('wallKind').textContent = isScene(selected)
    ? '场景循环'
    : isLocal(selected)
      ? '本地视频'
      : '全屏视频';
  $('editLength').hidden = !isScene(selected);
  if (isScene(selected))
    $('editLength').textContent =
      '当前循环 ' + (state.loops?.[selected]?.seconds || 5) + ' 秒 · 调整时长';
  const o = state.videos[selected];
  if (document.activeElement !== $('wallName')) $('wallName').value = state.pages[selected];
  for (const [key, [input, out]] of Object.entries(wallRanges)) {
    if (!$(input).matches(':active')) $(input).value = o[key];
    $(out).value = $(input).value + '%';
  }
  for (const k of Object.keys(wallWidgets)) {
    const on = o[k] >= 0;
    $('enable-' + k).checked = on;
    $('pos-' + k).disabled = !on;
    $('pos-' + k).value = on ? o[k] : wallDefaults[k];
  }
  $('wInk').value = o.ink;
  $('noWidgets').disabled = Object.keys(wallWidgets).every((k) => o[k] === -1);
  [...$('wSize').children].forEach((b, i) =>
    b.setAttribute('aria-pressed', o.size === [80, 100, 120][i]),
  );
}
function initWall() {
  try {
    for (const id of JSON.parse(localStorage.getItem('wall-favourites') || '[]')) wallStars.add(id);
  } catch {}
  $('pickFolder').onclick = pickMaterialFolder;
  $('modal').addEventListener('close', sampleWall);
  const manual = $('import').onclick;
  $('import').onclick = () => {
    manual();
    sampleWall();
  };
  let timer;
  function beginLibrary(origin) {
    source = origin;
    folderStatus();
    clearInterval(timer);
    timer = setInterval(async () => {
      if (
        !$('wallDialog').open ||
        !folders.length ||
        document.hidden ||
        $('modal').open ||
        addingWall ||
        scanning ||
        pollingFolders ||
        $('pickFolder').disabled
      )
        return;
      pollingFolders = true;
      try {
        await scanWall(null, true);
      } finally {
        pollingFolders = false;
      }
    }, 8000);
  }
  $('workshop').onclick = () => {
    beginLibrary('all');
    $('wallSearch').value = '';
    $('wallFilter').value = 'all';
    $('wallDialog').showModal();
    wallStream($('wallFrame'), null);
    wallStream($('layoutFrame'), null);
    scanWall();
  };
  $('wallClose').onclick = () => $('wallDialog').close();
  $('wallDialog').onclose = () => {
    clearInterval(timer);
    scanning = false;
    wallRequest++;
    selectWall(null);
    $('wallGrid').replaceChildren();
    wallRows = [];
    workshopRows = [];
    folders = [];
    folderSnapshot = '';
    styles();
  };
  $('wallFilter').onchange = $('wallSearch').oninput = wallList;
  $('wallReload').onclick = () => {
    folderStatus();
    scanWall();
  };
  $('loopSeconds').oninput = updateLength;
  for (const btn of $('loopPresets').children)
    btn.onclick = () => {
      $('loopSeconds').value = btn.textContent;
      updateLength();
    };
  $('editLength').onclick = () => {
    beginLibrary('steam');
    $('wallSearch').value = selected.slice(2);
    $('wallFilter').value = 'scene';
    $('wallDialog').showModal();
    wallStream($('wallFrame'), null);
    wallStream($('layoutFrame'), null);
    scanWall(selected);
  };
  $('recordAgain').onclick = async () => {
    const row = wallChoice;
    if (!isScene(row?.id) || !$('loopSeconds').reportValidity()) return;
    addingWall = true;
    updateLength();
    const res = await post({
      action: 'recordScene',
      id: row.id,
      seconds: $('loopSeconds').valueAsNumber,
    });
    addingWall = false;
    updateLength();
    if (!res && wallChoice === row)
      $('wallAction').textContent = '无法重新录制，请检查原场景是否已下载。';
  };
  $('cancelJob').onclick = () => {
    if (state.conversion?.busy) post({ action: 'cancelConversion', id: state.conversion.id });
  };
  $('addWall').onclick = async () => {
    if (!wallChoice) return;
    const row = wallChoice;
    const page = pageFor(row);
    if (page) {
      $('wallDialog').close();
      pageList.show(page);
      render();
      $('rows')
        .querySelector('[data-id="' + page + '"]')
        ?.scrollIntoView({ block: 'nearest' });
      return;
    }
    addingWall = true;
    $('addWall').disabled = true;
    if (row.folder) {
      let issue = '';
      const res = await post({ action: 'addMaterial', id: row.id }, null, (msg) => {
        issue = msg;
      });
      addingWall = false;
      if (!$('wallDialog').open) return;
      if (res) {
        row.page = res.result;
        wallList();
      }
      selectWall(wallChoice);
      if (wallChoice === row)
        $('wallAction').textContent = res
          ? '已加入页面库，点击上方按钮切换。'
          : issue || '添加失败，请检查文件。';
      return;
    }
    const res = await post({
      action: 'addVideo',
      id: row.id,
      seconds: isScene(row.id) ? $('loopSeconds').valueAsNumber : undefined,
    });
    addingWall = false;
    if (!$('wallDialog').open) return;
    if (res) wallList();
    if (wallChoice === row) {
      selectWall(row);
      if (!res || !res.conversion?.busy || !isScene(row.id))
        $('wallAction').textContent = res
          ? '已加入。点击上方按钮切换，也可继续挑选。'
          : '无法添加，请检查订阅后刷新。';
    } else selectWall(wallChoice);
  };
  $('wallName').onchange = () => editWall({}, $('wallName').value.trim() || state.pages[selected]);
  $('resetVideo').onclick = () => editWall(wallDefaults);
  $('noWidgets').onclick = () => editWall({ clock: -1, cpu: -1, gpu: -1 });
  $('wInk').onchange = () => editWall({ ink: $('wInk').value });
  [...$('wSize').children].forEach(
    (b, i) => (b.onclick = () => editWall({ size: [80, 100, 120][i] })),
  );
  for (const [k, name] of Object.entries(wallWidgets)) {
    const el = document.createElement('div');
    el.className = 'field';
    el.innerHTML =
      '<label><input type="checkbox" id="enable-' +
      k +
      '">' +
      name +
      '</label><select id="pos-' +
      k +
      '" aria-label="' +
      name +
      '位置"></select>';
    $('widgetList').append(el);
    const select = $('pos-' + k);
    wallSlots.forEach((t, i) => select.add(new Option(t, i)));
    select.onchange = () => positionWall(k, +select.value);
    $('enable-' + k).onchange = (e) => positionWall(k, e.target.checked ? +select.value : -1);
  }
  for (const [k, [input, out]] of Object.entries(wallRanges)) {
    $(input).oninput = () => {
      $(out).value = $(input).value + '%';
      if (performance.now() - wallLast > 100) {
        wallLast = performance.now();
        editWall({ [k]: +$(input).value });
      }
    };
    $(input).onchange = () => editWall({ [k]: +$(input).value });
  }
  const frame = $('wallFrame');
  frame.addEventListener(
    'wheel',
    (e) => {
      if (!state.videos[selected] || !e.deltaY || e.ctrlKey) return;
      e.preventDefault();
      editWall({
        zoom: Math.max(100, Math.min(200, state.videos[selected].zoom - 5 * Math.sign(e.deltaY))),
      });
    },
    { passive: false },
  );
  frame.onerror = () => {
    if (frame.hasAttribute('src')) frame.removeAttribute('src');
  };
  frame.onpointerdown = (e) => {
    if (!state.videos[selected]) return;
    frame.setPointerCapture(e.pointerId);
    wallDrag = { page: selected, x: e.clientX, y: e.clientY, options: state.videos[selected] };
  };
  frame.ondragstart = () => false;
  frame.onpointermove = frame.onpointerup = (e) => {
    if (!wallDrag || wallDrag.page !== selected) return;
    const finish = e.type === 'pointerup';
    if (!finish && performance.now() - wallLast < 100) return;
    const translate = (prev, delta, extent) =>
      extent <= 0
        ? prev
        : Math.max(
            0,
            Math.min(100, Math.round(prev - (delta * 100) / (frame.clientWidth * extent))),
          );
    wallLast = performance.now();
    const o = wallDrag.options,
      zoom = o.zoom / 100,
      scene = isScene(selected);
    editWall({
      x: translate(o.x, e.clientX - wallDrag.x, scene ? (16 / 9) * zoom - 1 : 1),
      y: translate(o.y, e.clientY - wallDrag.y, scene ? zoom - 1 : 1),
    });
    if (finish) wallDrag = null;
  };
  frame.onlostpointercapture = () => (wallDrag = null);
  document.addEventListener('visibilitychange', () => {
    if (state && !exiting) {
      sampleWall();
      styles();
    }
  });
}
