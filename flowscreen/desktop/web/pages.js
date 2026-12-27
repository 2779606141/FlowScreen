'use strict';
// Library selection, playlist ordering and startup page.
const pageList = (() => {
  let rot = false,
    drag,
    rowsKey = '';
  function playlist(order, first = state.first) {
    if (!order.length) {
      notify('轮换列表至少保留一页');
      return;
    }
    return post({ action: 'playlist', order, first }, '轮换设置已保存');
  }
  function move(k, to) {
    const list = state.order.filter((x) => x !== k);
    list.splice(to, 0, k);
    playlist(list);
  }
  function choose(k) {
    if (k === selected) return;
    selected = k;
    draft = state.styles[k];
    post({ action: 'show', id: k });
  }
  function rows() {
    const list = rot ? state.order : Object.keys(state.pages);
    const key = JSON.stringify([
      rot,
      state.pages,
      state.loops,
      state.mode,
      state.order,
      state.first,
      state.layoutEditors,
      state.online,
      state.generation === state.ack,
      selected,
    ]);
    if (key !== rowsKey) {
      rowsKey = key;
      const images = Object.keys(state.aspect || {}).filter((k) => k !== selected);
      $('copy').closest('label').hidden = !state.aspect?.[selected];
      $('copy').disabled = !images.length;
      $('copy').replaceChildren(
        new Option(images.length ? '从其他图片复制…' : '暂无其他图片', ''),
        ...images.map((k) => new Option(state.pages[k], k)),
      );
      $('all').innerHTML = '全部 <small>' + Object.keys(state.pages).length + '</small>';
      $('rotation').innerHTML = '轮换中 <small>' + state.order.length + '</small>';
      $('all').setAttribute('aria-pressed', !rot);
      $('rotation').setAttribute('aria-pressed', rot);
      $('listTip').textContent = rot ? '拖动或点击箭头调整切换顺序' : '勾选页面，加入快捷键轮换';
      const old = $('rows').scrollTop;
      $('rows').replaceChildren();
      list.forEach((k, i) => {
        const name = state.pages[k],
          on = state.order.includes(k),
          r = document.createElement('div');
        r.className = 'row';
        r.dataset.id = k;
        if (rot) {
          r.draggable = true;
          r.innerHTML = '<span class="index">' + String(i + 1).padStart(2, '0') + '</span>';
          r.ondragstart = (e) => {
            drag = k;
            e.dataTransfer.setData('text/plain', k);
          };
          r.ondragover = (e) => {
            if (drag) {
              e.preventDefault();
              r.classList.add('over');
            }
          };
          r.ondragleave = () => r.classList.remove('over');
          r.ondrop = (e) => {
            e.preventDefault();
            r.classList.remove('over');
            if (drag && drag !== k) move(drag, i);
            drag = null;
          };
          r.ondragend = () => {
            drag = null;
            r.classList.remove('over');
          };
        }
        const item = btn(
          '显示' + name,
          'choose',
          '<img alt="" class="thumb"><span class="name"></span>',
          () => choose(k),
        );
        item.classList.toggle('hasDraft', !!state.layoutEditors?.[k]);
        item.firstChild.src =
          (state.videos?.[k] ? '/wall/thumb?id=' : '/strip?id=') + encodeURIComponent(k);
        item.lastChild.textContent = name;
        if (
          state.mode === k &&
          ['Flow480', 'simulator'].includes(state.online) &&
          state.generation === state.ack
        )
          item.insertAdjacentHTML('beforeend', '<span class="live" title="当前显示"></span>');
        r.append(item);
        if (rot) {
          for (const d of [-1, 1]) {
            const a = btn(
              (d < 0 ? '上移' : '下移') + name,
              'icon',
              icon(d < 0 ? 'up' : 'down'),
              () => move(k, i + d),
            );
            a.disabled = i + d < 0 || i + d >= list.length;
            r.append(a);
          }
        } else {
          if (state.videos?.[k] && !on && k !== state.mode)
            r.append(
              btn('移除' + name, 'icon', icon('trash'), () =>
                modal(
                  '移除视频页面',
                  isScene(k)
                    ? '<p>移除此页、组件设置和本地生成的循环视频，保留 Steam 场景订阅。</p>'
                    : isLocal(k)
                      ? '<p>只移除此页和本地引用，保留原视频。</p>'
                      : '<p>只移除本页和组件设置，保留 Steam 订阅和原视频。</p>',
                  () => {
                    $('modal').close();
                    post({ action: 'remove', id: k }, '已移出页面库');
                  },
                  '移除',
                ),
              ),
            );
          if (k.startsWith('u') && !on && k !== state.mode)
            r.append(
              btn('移除' + name, 'icon', icon('trash'), () =>
                modal(
                  '移除图片',
                  '<p>将从页面库移除此素材，本机原图保留。</p>',
                  () => {
                    $('modal').close();
                    post({ action: 'remove', id: k }, '已移出页面库');
                  },
                  '移除',
                ),
              ),
            );
          const add = btn(
            (on ? '移出轮换 · ' : '加入轮换 · ') + name,
            'check',
            on ? icon('check') : '',
            () => playlist(on ? state.order.filter((x) => x !== k) : [...state.order, k]),
          );
          add.setAttribute('aria-pressed', on);
          r.append(add);
        }
        $('rows').append(r);
      });
      $('rows').scrollTop = old;
      $('first').replaceChildren(
        ...state.order.map((k) => new Option(state.pages[k], k)),
        new Option('上次显示', 'last'),
      );
    }
    $('first').value = state.first;
    for (const r of $('rows').children) {
      r.classList.toggle('selected', r.dataset.id === selected);
      r.querySelector('.choose').setAttribute('aria-pressed', r.dataset.id === selected);
    }
    $('dots').innerHTML =
      list.length <= 10
        ? list.map((k) => '<span class="' + (k === selected ? 'on' : '') + '"></span>').join('')
        : '';
    for (const id of ['prev', 'next']) $(id).disabled = list.length < 2 && list.includes(selected);
  }
  function turn(d) {
    const list = rot ? state.order : Object.keys(state.pages),
      i = list.indexOf(selected);
    choose(list[i < 0 ? (d > 0 ? 0 : list.length - 1) : (i + d + list.length) % list.length]);
  }
  function init() {
    $('first').onchange = () => playlist(state.order, $('first').value);
    $('all').onclick = () => {
      rot = false;
      render();
    };
    $('rotation').onclick = () => {
      rot = true;
      render();
    };
    $('prev').onclick = () => turn(-1);
    $('next').onclick = () => turn(1);
  }
  return {
    init,
    render: rows,
    show(id) {
      rot = false;
      choose(id);
    },
  };
})();
