'use strict';
const templatePanel = (() => {
  function renderStyles(spec) {
    const panel = $('stylePanel');
    panel.hidden = !spec.source || selected === 'music';
    if (panel.hidden) return;
    $('saveStyle').disabled = !spec.layers.media.on;
    $('sceneLength').hidden = !isScene(selected);
    if (isScene(selected))
      $('sceneLength').textContent =
        '场景循环 ' + (state.loops?.[selected]?.seconds || 5) + ' 秒 · 调整时长';
    const entries = Object.entries(state.mediaTemplates || {}),
      list = $('savedStyles');
    $('customStyles').hidden = !entries.length;
    const sig = JSON.stringify(entries);
    if (list.dataset.items !== sig) {
      const old = list.value;
      list.replaceChildren(...entries.map(([id, name]) => new Option(name, id)));
      if (state.mediaTemplates?.[old]) list.value = old;
      list.dataset.items = sig;
    }
    renderPresets(spec);
  }
  function renderPresets(spec) {
    const group = $('layoutTemplates'),
      items = Object.entries(state.layoutPresets);
    const signature = JSON.stringify(items);
    if (group.dataset.items !== signature) {
      group.dataset.items = signature;
      group.replaceChildren();
      for (const [id, entry] of items) {
        const b = document.createElement('button');
        b.dataset.preset = id;
        b.textContent = entry.name;
        b.title = entry.description;
        b.onclick = () => {
          rememberLayout();
          layerKey = 'media';
          layerMode = 'crop';
          post({ action: 'layout', editor, id: selected, preset: id });
        };
        group.append(b);
      }
    }
    const visible = spec.order.filter((k) => spec.layers[k].on);
    const matching = items.filter(
      ([, entry]) =>
        visible.length === Object.keys(entry.layers).length &&
        visible.every((k) => Object.hasOwn(entry.layers, k)),
    );
    // When several presets share the same components, prefer explicit overrides.
    const specificity = ([, entry]) =>
      Object.values(entry.layers).reduce((n, v) => n + Object.keys(v).length, 0);
    matching.sort((a, b) => specificity(b) - specificity(a));
    const exact = matching.find(
      ([, entry]) =>
        entry.height === spec.height &&
        visible.every((k) => equal(entry.layers[k], spec.layers[k])),
    );
    const active = exact?.[0] || (matching.length === 1 ? matching[0][0] : '');
    for (const b of group.children) b.setAttribute('aria-pressed', b.dataset.preset === active);
  }
  function initStyles() {
    $('sceneLength').onclick = () => $('editLength').click();
    $('saveStyle').onclick = () => {
      const page = selected;
      modal(
        '保存为模板',
        '<p>保存组件、样式、图层顺序、画框尺寸和底色。套用时保留目标页的素材、缩放与取景位置。</p><input id="templateName" maxlength="24" placeholder="输入模板名称" aria-label="模板名称"><p id="templateProblem" role="status"></p>',
        async () => {
          const field = $('templateName'),
            name = field.value.trim(),
            problem = $('templateProblem');
          if (!name) {
            problem.textContent = '请输入模板名称';
            field.focus();
            return;
          }
          const res = await post(
            { action: 'saveTemplate', editor, id: page, name },
            null,
            (msg) => (problem.textContent = msg),
          );
          if (!res || field !== $('templateName')) return;
          $('modal').close();
          $('savedStyles').value = res.result;
          notify('模板已保存 · ' + name);
        },
        '保存模板',
      );
      $('templateName').focus();
      $('templateName').onkeydown = (e) => {
        if (e.key === 'Enter' && !e.isComposing) {
          e.preventDefault();
          $('ok').click();
        }
      };
    };
    $('useStyle').onclick = () => {
      const template = $('savedStyles').value;
      if (!template) return;
      rememberLayout();
      layerKey = 'media';
      layerMode = 'crop';
      post({ action: 'layout', editor, id: selected, template }, '已套用模板，可撤销');
    };
    $('deleteStyle').onclick = () => {
      const template = $('savedStyles').value;
      if (!template) return;
      modal(
        '删除模板？',
        '<p>删除「<strong id="removedName"></strong>」后，已经套用该模板的页面保持不变。</p>',
        () => {
          $('modal').close();
          return post({ action: 'deleteTemplate', template }, '已删除模板');
        },
        '删除模板',
      );
      $('removedName').textContent = state.mediaTemplates[template];
    };
  }

  return { init: initStyles, render: renderStyles };
})();
