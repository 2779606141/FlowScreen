const view = document.getElementById('live'),
  note = document.getElementById('note');
let timer,
  failed = false;
function updateSize() {
  clearTimeout(timer);
  if (!document.fullscreenElement) {
    view.removeAttribute('src');
    if (!failed) note.textContent = '按 Esc 退出全屏，停止输出。';
    return;
  }
  timer = setTimeout(() => {
    const scale = Math.min(devicePixelRatio || 1, 2048 / Math.max(innerWidth, innerHeight));
    const w = Math.round(innerWidth * scale),
      h = Math.round(innerHeight * scale);
    if (Math.min(w, h) < 120 || Math.max(w, h) > 6 * Math.min(w, h)) {
      failed = true;
      note.textContent = '屏幕比例超出范围，支持最长边为短边 6 倍以内的显示器。';
      document.exitFullscreen();
      return;
    }
    view.src = '/screen.mjpg?w=' + w + '&h=' + h;
  }, 200);
}
document.getElementById('start').onclick = async () => {
  failed = false;
  try {
    await view.requestFullscreen();
  } catch {
    note.textContent = '浏览器未允许全屏，请检查权限。';
  }
};
view.onerror = () => {
  if (!document.fullscreenElement || !view.hasAttribute('src')) return;
  failed = true;
  note.textContent = '未收到画面，请确认控制台正在运行后重试。';
  document.exitFullscreen();
};
document.addEventListener('fullscreenchange', updateSize);
window.addEventListener('resize', updateSize);
