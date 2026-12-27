'use strict';
const scenePanel = (() => {
  // Layout selection and sample events stay inside the tab. Only settings persist.
  const sceneNames = ['空闲', '1 项', '2 项', '3 项', '4 项', '5 项', '6 项', '7 项及以上'];
  const statusNames = {
    normal: '正常运行',
    empty: '暂无任务',
    mixed: '多条未读',
    answer: '等你回答',
    confirm: '等你确认',
    approval: '等待审批',
    done: '未读回答',
    failed: '任务失败',
    stopped: '任务中断',
    start: '刚刚启动',
    stale: '等待更新',
    noquota: '暂无额度',
  };
  let scenePin = null,
    demoEvent = '',
    demoPage = 0,
    sceneTab = 0,
    fieldKey = '',
    lastN = -1;
  let lastLiveN = 1;
  const sceneNum = () => scenePin ?? Math.min(state.taskCount ?? lastLiveN, 7);
  function pickScene(n, event = '') {
    scenePin = n;
    demoPage = 0;
    demoEvent = event;
    lastId = '';
    render();
  }
  function changeScene(patch) {
    const scene = String(sceneNum());
    const value = { ...state.scenes[scene], ...patch };
    if (equal(value, state.scenes[scene])) return;
    state.scenes[scene] = value;
    post({ action: 'scene', scene, value });
  }
  function init() {
    sceneNames.forEach((s, n) => {
      const b = btn(s, '', n === 7 ? '7 项+' : s, () => pickScene(n));
      $('sceneGrid').append(b);
    });

    $('backToLive').onclick = () => pickScene(null);
    $('sceneEvent').onchange = (e) =>
      e.target.value === 'live' ? pickScene(null) : pickScene(sceneNum(), e.target.value);
    [...$('sceneTabs').children].forEach(
      (b, i) =>
        (b.onclick = () => {
          sceneTab = i;
          render();
        }),
    );
    [...$('samplePage').children].forEach(
      (b, i) =>
        (b.onclick = () => {
          scenePin = 7;
          demoPage = i;
          render();
        }),
    );
    $('sceneCopy').onchange = () => {
      const from = $('sceneCopy').value;
      $('sceneCopy').value = '';
      if (from === 'page') {
        const { clock, ink, size } = state.styles.multi;
        changeScene({ clock, ink, size });
      } else if (from !== '') {
        const src = state.scenes[from],
          n = sceneNum();
        const delta = { ...src };
        if (n !== Number(from)) {
          delete delta.recent;
          delete delta.period;
        }
        if (n === 1 && Number(from) !== 1 && delta.notes) delta.notes = 3;
        changeScene(delta);
      }
    };
    $('sceneReset').onclick = () => changeScene(state.sceneDefault);
  }
  function sceneFields(n) {
    const parent = $('sceneFields');
    parent.replaceChildren();
    function hint(s) {
      const p = document.createElement('p');
      p.className = 'sceneHelp';
      p.textContent = s;
      parent.append(p);
    }
    function field(name, k) {
      const div = document.createElement('div');
      div.className = 'field';
      const title = document.createElement('span');
      title.textContent = name;
      div.append(title);
      parent.append(div);
      addFieldReset(div, 'scene-' + k, name, () => changeScene({ [k]: state.sceneDefault[k] }));
      return div;
    }
    function toggle(k, name, yes = true) {
      const b = btn(name, 'toggle', '<span></span>', () =>
        changeScene({ [k]: state.scenes[sceneNum()][k] ? (yes === true ? false : 0) : yes }),
      );
      b.setAttribute('role', 'switch');
      b.dataset.toggle = k;
      field(name, k).append(b);
    }
    function options(k, name, values, seg = false) {
      const row = field(name, k);
      if (seg) {
        const group = document.createElement('div');
        group.className = 'segments';
        for (const [value, label] of values) {
          const b = btn(name + ' ' + label, '', label, () => changeScene({ [k]: value }));
          b.dataset.key = k;
          b.dataset.setting = String(value);
          group.append(b);
        }
        row.append(group);
      } else {
        const select = document.createElement('select');
        select.setAttribute('aria-label', name);
        select.dataset.key = k;
        for (const [v, t] of values) select.add(new Option(t, v));
        select.onchange = () =>
          changeScene({
            [k]: typeof values[0][0] === 'number' ? Number(select.value) : select.value,
          });
        row.append(select);
      }
    }
    if (sceneTab === 0) {
      if (!n)
        options('recent', '每页未读结果', [
          [0, '不显示'],
          [1, '每页 1 条'],
          [2, '每页 2 条'],
          [3, '每页 3 条'],
        ]);
      else if (n === 1)
        options('notes', '进展记录', [
          [0, '只显示状态'],
          [1, '最新 1 条'],
          [2, '最近 2 条'],
          [3, '最近 3 条'],
        ]);
      else toggle('notes', '最新进展', 3);
      toggle('tokens', '本轮 Token');
      if (n) toggle('duration', '任务时长');
      toggle('quota', '本周剩余额度');
      options('period', n === 7 ? '自动翻页' : n ? '提醒轮播' : '未读翻页', [
        [5, '每 5 秒'],
        [8, '每 8 秒'],
        [12, '每 12 秒'],
        [20, '每 20 秒'],
      ]);
      hint(
        !n
          ? '每页条数越少，能看到的回答越长。未读结果超出一页时自动翻页。'
          : n === 7
            ? '每页最多 6 项，待处理任务优先。示例用 8 项任务演示翻页。'
            : '进展摘自对话中的公开说明。Token 含缓存输入和输出，K 表示千，M 表示百万。',
      );
    } else if (sceneTab === 1) {
      options('clock', '时间字体', [
        ['wide', 'Flow Wide'],
        ['electro', 'Electrolize'],
        ['segment', 'Segment'],
      ]);
      options(
        'size',
        '时间大小',
        [
          [84, '小'],
          [92, '中'],
          [100, '大'],
        ],
        true,
      );
      options(
        'ink',
        '时间颜色',
        [
          ['white', '纯白'],
          ['ice', '冰蓝'],
          ['mint', '薄荷'],
        ],
        true,
      );
      hint('时钟随任务数量自动切换。修改这里的外观只影响所选布局。');
    } else {
      if (n)
        options(
          'accent',
          '待处理颜色',
          [
            ['amber', '琥珀'],
            ['rose', '珊瑚'],
            ['sky', '天蓝'],
          ],
          true,
        );
      if (n)
        options('banner', '失败和中断提示', [
          [0, '关闭'],
          [15, '15 秒'],
          [30, '30 秒'],
          [60, '60 秒'],
          [90, '90 秒'],
        ]);
      toggle('done', '未读回答摘要');
      toggle('failed', '任务失败');
      toggle('stopped', '任务中断');
      hint(
        n
          ? '回答摘要在顶部轮播，直到 Codex 标记已读。提问和审批仍优先显示。'
          : '摘要摘自最终回答。Codex 标为已读后，对应结果自动隐藏。',
      );
    }
  }
  function sceneUI() {
    if (state.taskCount != null) lastLiveN = state.taskCount;
    const n = sceneNum(),
      opts = state.scenes[n],
      live = state.taskCount;
    const sample = scenePin !== null;
    const key = n + '-' + sceneTab;
    if (lastN !== n) {
      lastN = n;
      const events = n
        ? [
            'normal',
            'answer',
            'confirm',
            'approval',
            'done',
            'failed',
            'stopped',
            'start',
            'stale',
            'noquota',
          ]
        : ['empty', 'mixed', 'done', 'failed', 'stopped', 'noquota'];
      $('sceneEvent').replaceChildren(
        new Option('跟随实屏', 'live'),
        ...events.map((e) => new Option(statusNames[e], e)),
      );
      $('sceneCopy').replaceChildren(
        new Option('从本页其他场景复制…', ''),
        ...sceneNames.flatMap((s, i) => (i === n ? [] : [new Option(s, i)])),
        new Option('恢复原页面时钟', 'page'),
      );
    }
    if (fieldKey !== key) {
      fieldKey = key;
      sceneFields(n);
    }
    $('sceneEvent').value = sample ? demoEvent || (n ? 'normal' : 'mixed') : 'live';
    $('follow').textContent =
      live == null ? '实屏未同步' : '实屏 · ' + (live ? live + ' 项' : '空闲');
    $('follow').classList.toggle('online', live != null);
    $('pagesDemo').hidden = n !== 7;
    $('sceneReset').disabled = equal(opts, state.sceneDefault);
    $('sceneScope').textContent = '只修改「' + sceneNames[n] + '」布局 · 自动保存';
    for (const [id, v] of [
      ['sceneGrid', n],
      ['samplePage', demoPage],
      ['sceneTabs', sceneTab],
    ]) {
      [...$(id).children].forEach((b, i) => {
        b.setAttribute('aria-pressed', v === i);
        if (id === 'sceneGrid') b.classList.toggle('now', live != null && Math.min(live, 7) === i);
      });
    }
    for (const b of $('sceneFields').querySelectorAll('[data-toggle]'))
      b.setAttribute('aria-checked', !!opts[b.dataset.toggle]);
    for (const el of $('sceneFields').querySelectorAll('[data-key]')) {
      const v = String(opts[el.dataset.key]);
      if (el.tagName === 'SELECT') el.value = v;
      else el.setAttribute('aria-pressed', v === el.dataset.setting);
    }
  }
  function showDemo() {
    const n = sceneNum(),
      event = $('sceneEvent').value;
    const opts = state.scenes[n];
    const caption = sceneNames[n] + ' · ' + statusNames[event];
    $('previewLabel').textContent = '场景预览';
    $('title').textContent = 'AI 多任务';
    $('backToLive').hidden = false;
    $('sync').classList.remove('ok');
    $('sync').textContent = caption + ' · 示例';
    $('hint').textContent = pending
      ? '正在保存设置…'
      : '示例仅在网页显示，设置按真实任务数自动生效';
    if (
      ['done', 'failed', 'stopped'].includes(event) &&
      (!opts[event] || !(n ? event === 'done' || opts.banner : opts.recent))
    )
      $('hint').textContent = '此布局已关闭相应提醒，示例不会显示该提示';
    const url =
      '/multi.png?' +
      new URLSearchParams({ n: n === 7 ? 8 : n, event, page: demoPage, v: state.generation });
    if (lastId !== url) {
      lastId = url;
      $('multiFrame').hidden = false;
      $('multiFrame').src = url;
    }
  }

  return {
    init,
    render: sceneUI,
    preview: showDemo,
    get pinned() {
      return scenePin !== null;
    },
    reset() {
      scenePin = null;
      demoEvent = '';
      demoPage = 0;
    },
  };
})();
