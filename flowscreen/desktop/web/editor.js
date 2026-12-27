'use strict';
const editorPanel = (() => {
  function overview(spec, visible) {
    const movie = state.videos?.[selected],
      other = state.layoutEditors[selected];
    $('overviewState').textContent = other ? '其他窗口编辑中' : '已保存';
    const rows = $('overviewRows');
    const entries = visible
      .slice()
      .reverse()
      .map((k) => {
        const item = spec.layers[k];
        let detail = item.size + '%';
        if (k === 'media') detail = item.size + '% × ' + spec.height + '%';
        else if (k === 'cpu' || k === 'gpu')
          detail =
            { ring: '圆环', tick: '刻度环', bar: '横向条', steps: '分段条', badge: '数字' }[
              item.look
            ] || detail;
        return [layerName(k), detail];
      });
    if (!entries.length) entries.push(['暂无显示内容', '点击编辑布局']);
    const signature = JSON.stringify(entries);
    if (rows.dataset.items !== signature) {
      rows.dataset.items = signature;
      rows.replaceChildren();
      for (const [title, value] of entries) {
        const row = document.createElement('div'),
          name = document.createElement('span'),
          size = document.createElement('small');
        row.className = 'field';
        name.textContent = title;
        size.textContent = value;
        row.append(name, size);
        rows.append(row);
      }
    }
    $('movieInfo').hidden = !movie;
    if (movie) {
      const title = $('movieTitle');
      if (document.activeElement !== title || title.dataset.page !== selected) {
        title.dataset.page = selected;
        title.value = state.pages[selected];
      }
      $('movieDuration').hidden = !isScene(selected);
      if (isScene(selected))
        $('movieDuration').textContent =
          '场景循环 ' + (state.loops?.[selected]?.seconds || 5) + ' 秒 · 调整时长';
    }
  }
  function initEditor() {
    $('movieTitle').onchange = (e) => {
      if (e.target.dataset.page === selected)
        editWall({}, e.target.value.trim() || state.pages[selected]);
    };
    $('movieDuration').onclick = () => $('editLength').click();
    $('layoutOpen').onclick = () => {
      const id = selected,
        takeOver = state.layoutEditors[id];
      const begin = () => {
        if (id !== selected) return;
        layoutHistory.delete(id);
        undoStamp = 0;
        layerPage = '';
        layerPanel.reset();
        listSignature = '';
        return post({ action: 'beginLayout', id, editor, takeOver });
      };
      if (!takeOver) return begin();
      modal(
        '接手这份草稿？',
        '<p>另一个窗口正在编辑此页。接手后会保留当前调整，原窗口将停止编辑。</p>',
        () => {
          $('modal').close();
          return begin();
        },
        '接手编辑',
      );
      $('cancelExit').hidden = false;
    };
    for (const [button, action, text] of [
      ['layoutSave', 'saveLayout', '已保存当前页面'],
      ['layoutCancel', 'cancelLayout', '已恢复编辑前的布局'],
    ]) {
      $(button).onclick = async () => {
        if (!editing() || pending) return;
        const id = selected;
        if (await post({ action, id, editor }, text)) layoutHistory.delete(id);
      };
    }
    $('priorLayout').onclick = () => {
      rememberLayout();
      post({ action: 'layout', editor, id: selected, preset: 'prior' }, '已导入历史布局，可撤销');
    };
    $('layoutDefault').onclick = () => {
      const id = selected;
      modal(
        '恢复默认布局？',
        '<p>仅将本页的图层和取景恢复到初始状态。可撤销，点击保存后才会保留。已存模板不受影响。</p>',
        () => {
          $('modal').close();
          if (id !== selected || !editing()) return;
          rememberLayout();
          layerKey = layerPrimary();
          layerMode = 'crop';
          return post(
            { action: 'layout', id, editor, preset: 'default' },
            '已恢复默认布局，可撤销',
          );
        },
        '恢复默认布局',
      );
      $('cancelExit').hidden = false;
    };
    window.addEventListener('beforeunload', (e) => {
      if (!exiting && hasDrafts()) {
        e.preventDefault();
        e.returnValue = true;
      }
    });
    window.addEventListener('pagehide', () => {
      if (!token || exiting || !hasDrafts()) return;
      fetch('/api/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Flow': token },
        body: JSON.stringify({ action: 'closeEditor', editor }),
        keepalive: true,
      }).catch(() => {});
    });
    window.addEventListener('pageshow', (e) => {
      if (e.persisted) refresh();
    });
  }

  return { init: initEditor, overview };
})();
