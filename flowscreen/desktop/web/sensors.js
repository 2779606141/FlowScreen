'use strict';
const sensorKinds = {
  Temperature: '温度',
  Load: '占用率',
  Clock: '频率',
  Power: '功耗',
  Fan: '风扇转速',
  Control: '控制百分比',
  Voltage: '电压',
  Current: '电流',
  Data: '容量',
  SmallData: '容量',
  Throughput: '传输速度',
  Level: '使用比例',
  Factor: '系数 / 计数',
  Timing: '时序',
  Frequency: '频率',
  Energy: '能量',
  Flow: '流量',
  TimeSpan: '时长',
  Humidity: '湿度',
};
const sensorNames = {
  'Core (Tctl/Tdie)': 'CPU 温度',
  'CPU Package': 'CPU 封装',
  'CPU Total': 'CPU 总占用',
  'GPU Core': 'GPU 核心',
  'GPU Memory Junction': '显存结温',
  'GPU Memory': '显存',
  'GPU Memory Used': '显存已用',
  'GPU Memory Total': '显存总量',
  'GPU Package': 'GPU 封装',
  'GPU Power': '显卡功耗',
  'Memory Used': '已用内存',
  'Memory Available': '可用内存',
  'Upload Speed': '上传速度',
  'Download Speed': '下载速度',
  'Read Rate': '读取速度',
  'Write Rate': '写入速度',
  'Cores (Average)': '平均频率',
  'Cores (Average Effective)': '有效频率',
  'Used Space': '空间占用',
};
function sensorName(row) {
  let name =
    sensorNames[row.name] ||
    row.name
      .replace(/^GPU Fan /, '显卡风扇 ')
      .replace(/^Fan #/, '风扇 #')
      .replace(/^GPU Hot Spot /, '显卡热点 ')
      .replace(/^Temperature #/, '温度 #');
  if (['CPU Package', 'GPU Package', 'GPU Core', 'GPU Memory'].includes(row.name))
    name += ' ' + (sensorKinds[row.kind] || row.kind);
  return name;
}
function defaultSensorName(row) {
  return Array.from(sensorName(row).replace(/\s+/g, ' ').trim()).slice(0, 24).join('') || '传感器';
}
function sensorLabelField(item) {
  const row = document.createElement('label'),
    el = document.createElement('input');
  row.className = 'field';
  row.textContent = '显示名称';
  el.type = 'text';
  el.id = 'layer-label';
  el.maxLength = 32;
  el.value = item.label;
  el.onchange = () => {
    const label = el.value.trim().replace(/[\s\u0000-\u001f]+/g, ' ');
    if (!label) {
      el.value = layoutSpec().layers[layerKey].label;
      return;
    }
    if (label !== layoutSpec().layers[layerKey].label) modifyLayer((s, l) => (l.label = label));
  };
  el.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.isComposing) el.blur();
  };
  row.append(el);
  $('layerInputs').append(row);
  addFieldReset(row, el.id, '显示名称', async () => {
    const key = layerKey,
      page = selected;
    try {
      const common = await fetch('/api/sensors?essential', {
        headers: { 'X-Flow': token },
        cache: 'no-store',
      }).then((r) => r.json());
      let source = common.rows.find((r) => r.id === item.id);
      if (!source) {
        const res = await fetch('/api/sensors', {
          headers: { 'X-Flow': token },
          cache: 'no-store',
        });
        source = (await res.json()).rows.find((r) => r.id === item.id);
      }
      if (!source) return notify('当前没有这个传感器的读数，已保留名称');
      if (selected !== page || layerKey !== key || layoutSpec()?.layers[key]?.id !== item.id)
        return;
      const label = source.label || defaultSensorName(source);
      if (label !== layoutSpec().layers[key].label) modifyLayer((s, l) => (l.label = label));
    } catch {
      notify('传感器服务暂不可用，已保留名称');
    }
  });
}
function initSensors() {
  const dialog = $('sensorDialog'),
    search = $('sensorSearch');
  const list = $('sensorResults'),
    confirm = $('sensorConfirm'),
    count = $('sensorCount');
  let picked = new Map(),
    rows = [],
    timer,
    page,
    run = 0,
    values = new Map(),
    signature = '',
    connected = false;
  const used = () => layoutSpec()?.order.filter((k) => k.startsWith('sensor_')).length || 0;
  function update() {
    const max = 32 - used();
    count.textContent =
      picked.size > max
        ? '本页还可添加 ' + max + ' 项'
        : picked.size
          ? '已选 ' + picked.size + ' 项'
          : '可多选';
    confirm.disabled = !picked.size || picked.size > max || page !== selected || !editing();
  }
  function filter() {
    list.replaceChildren();
    values.clear();
    const terms = search.value.trim().toLowerCase().split(/\s+/);
    let last = '',
      n = 0;
    for (const r of rows) {
      const txt = [
        r.category,
        r.device,
        r.label,
        r.name,
        r.kind,
        sensorKinds[r.kind],
        r.unit,
        r.group === 'Network' ? '网速 wifi wi-fi 以太网 自动跟随' : '',
      ]
        .join(' ')
        .toLowerCase();
      if (!terms.every((t) => txt.includes(t))) continue;
      const key = r.category + ' ' + r.device;
      if (last !== key) {
        last = key;
        const h = document.createElement('h3'),
          model = document.createElement('small');
        h.textContent = r.category;
        model.textContent =
          r.group === 'Network'
            ? '按流量自动跟随 · ' + r.device
            : r.category === '内存'
              ? '物理内存'
              : r.device;
        h.append(model);
        list.append(h);
      }
      const label = document.createElement('label'),
        box = document.createElement('input'),
        desc = document.createElement('span'),
        value = document.createElement('b');
      box.type = 'checkbox';
      box.checked = picked.has(r.id);
      box.onchange = () => {
        if (box.checked) picked.set(r.id, r);
        else picked.delete(r.id);
        update();
      };
      desc.textContent = r.label;
      label.append(box, desc, value);
      list.append(label);
      values.set(r.id, value);
      n++;
    }
    if (n && !connected) {
      const info = document.createElement('p');
      info.className = 'note';
      info.textContent = '其他硬件指标等待采集服务连接。';
      list.append(info);
    }
    if (!n) {
      const note = document.createElement('p');
      note.className = 'note';
      note.textContent = rows.length
        ? '没有匹配的常用指标。'
        : connected
          ? '当前设备暂无可用的常用指标。'
          : '正在等待采集服务。若持续无数据，请右键托盘图标 → 硬件传感器 → 安装或修复采集服务。';
      list.append(note);
    }
    list.scrollTop = 0;
    update();
    refreshValues();
  }
  function refreshValues() {
    for (const r of rows) {
      const el = values.get(r.id);
      if (!el) continue;
      const precision = ['Temperature', 'Power', 'Load'].includes(r.kind)
        ? 1
        : r.kind === 'Data' || r.kind === 'Throughput'
          ? 2
          : 0;
      el.textContent = r.value === null ? '—' : +r.value.toFixed(precision) + ' ' + r.unit;
    }
  }
  async function load(id) {
    if (id !== run || !dialog.open) return;
    if (selected !== page || !editing()) {
      dialog.close();
      return;
    }
    try {
      const res = await fetch('/api/sensors?essential', {
        headers: { 'X-Flow': token },
        cache: 'no-store',
      });
      if (!res.ok) throw Error();
      const data = await res.json();
      if (!dialog.open || id !== run) return;
      rows = data.rows;
      connected = data.connected;
      const sig = JSON.stringify([connected, rows.map((r) => [r.id, r.device])]);
      if (signature !== sig) {
        signature = sig;
        const active = new Set(rows.map((r) => r.id));
        for (const key of picked.keys()) if (!active.has(key)) picked.delete(key);
        filter();
      } else refreshValues();
    } catch {
      if (id !== run) return;
      signature = '';
      list.textContent = '暂时无法连接采集服务，正在重试…';
      confirm.disabled = true;
    }
    if (id === run && dialog.open) timer = setTimeout(() => load(id), 1500);
  }
  $('sensorOpen').onclick = () => {
    picked.clear();
    rows = [];
    signature = '';
    connected = false;
    search.value = '';
    page = selected;
    filter();
    dialog.showModal();
    load(++run);
  };
  $('sensorClose').onclick = () => dialog.close();
  dialog.onclose = () => {
    run++;
    clearTimeout(timer);
  };
  search.oninput = filter;
  confirm.onclick = () => {
    if (page !== selected || !editing() || !picked.size || used() + picked.size > 32) return;
    const start = used();
    dialog.close();
    modifyLayer((s) => {
      let i = start;
      for (const row of picked.values()) {
        const key = 'sensor_' + crypto.randomUUID().replaceAll('-', '').slice(0, 16);
        if (i === start) layerKey = key;
        const label = row.label;
        // Prefer the middle band, keeping clear of the stock clock and dials.
        const total = start + picked.size;
        const cols = total <= 10 ? 2 : total <= 21 ? 3 : 4;
        const size = cols === 2 ? 38 : cols === 3 ? 30 : 23;
        const x = Math.round((((i % cols) + 0.12) * 100) / (cols - 1 + 0.24));
        const y =
          cols === 2
            ? [38, 60, 17, 81, 100][Math.floor(i / 2)]
            : Math.round((100 * Math.floor(i / cols)) / (cols === 3 ? 6 : 7));
        s.layers[key] = {
          id: row.id,
          label,
          on: true,
          x,
          y,
          size,
          opacity: 100,
          ink: 'white',
          shade: 65,
          look: 'stack',
          digits: 'auto',
        };
        s.order.push(key);
        i++;
      }
    });
  };
}
