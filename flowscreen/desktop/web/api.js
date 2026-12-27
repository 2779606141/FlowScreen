'use strict';
// One queue for writes. A stale poll must never overwrite a newer edit.
const dashboardApi = (() => {
  let serial = 0,
    lastState = '';
  function update(res) {
    // Reload only our local control panel after an asset update, never while editing.
    if (
      res.uiRev &&
      document.documentElement.dataset.build !== res.uiRev &&
      !pending &&
      !hasDrafts() &&
      !$('modal').open
    ) {
      location.reload();
      return;
    }
    lastState = JSON.stringify(res);
    if (res.token) token = res.token;
    state = res;
    selected = res.mode;
    draft = state.styles[selected];
    $('exit').hidden = !state.standalone;
    warning(
      state.error || (!state.temps && !state.sleeping ? '独立程序未连接，外观会保存在本机。' : ''),
    );
    render();
  }
  let queue = Promise.resolve();
  function post(body, toast, onError) {
    pending++;
    serial++;
    render();
    async function send() {
      let res;
      try {
        const r = await fetch('/api/control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Flow': token },
          body: JSON.stringify(body),
          keepalive: ['appearance', 'saveLayout', 'cancelLayout'].includes(body.action),
        });
        const data = await r.json();
        if (!r.ok) throw Error(data.error || '连接已更新，请重试');
        res = data;
        if (toast) notify(toast);
        return res;
      } catch (e) {
        if (onError) onError(e.message);
        else notify(e.message);
      } finally {
        pending--;
        if (!pending) {
          if (res) {
            update(res);
            setTimeout(refresh, 160);
          } else {
            lastState = '';
            refresh();
          }
        }
      }
    }
    queue = queue.then(send, send);
    return queue;
  }
  async function refresh() {
    if (exiting || pending || document.hidden) return;
    const id = ++serial;
    try {
      const r = await fetch('/api/state');
      if (!r.ok) throw Error();
      const obj = await r.json();
      if (id === serial) {
        if (JSON.stringify(obj) === lastState) {
          styles();
          return;
        }
        update(obj);
      }
    } catch {
      if (id === serial) {
        lastState = '';
        warning('快捷键助手未连接，正在重连…');
        $('status').classList.remove('on');
        $('status').textContent = '连接中…';
        $('sync').textContent = '连接中…';
      }
    }
  }

  return {
    post,
    refresh,
    invalidate() {
      serial++;
    },
  };
})();
const { post, refresh } = dashboardApi;
