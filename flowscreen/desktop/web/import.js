'use strict';
function initImport() {
  $('import').onclick = () => {
    let movie = false,
      added = '';
    modal(
      '导入本地素材',
      `<div class="segments" id="importType"><button aria-pressed="true">图片</button><button id="importVideo" aria-pressed="false">视频</button></div>
 <div id="imageChoice"><input type="file" id="file" hidden accept="image/jpeg,image/png,image/webp">
 <button type="button" id="imageDrop" aria-label="选择或更换图片">
 <span class="dropEmpty"><svg aria-hidden="true" viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="8" width="28" height="25" rx="5"/><path d="M6 28l8-8 6 6 4-4 9 8"/><circle cx="23" cy="16" r="2.4"/><path d="M33 3v10m-5-5h10" stroke-width="6" stroke="#f5f6ff"/><path d="M33 3v10m-5-5h10"/></svg>
 <strong>点击选择图片<span> 或拖放到这里</span></strong><small>JPG、PNG、WebP · 最大 8 MB</small></span>
 <img id="uploadPic" hidden alt="导入预览"><span class="replaceImage">更换图片</span>
 </button><label class="field">页面名称<input id="filename" maxlength="16" placeholder="如 夜色"></label><p class="note" id="filetip" role="status">默认居中铺满，不叠加组件，可随时缩小至完整显示。</p></div>
 <div id="videoChoice" hidden><p>全屏静音循环，可拖动取景、滚轮缩放并添加小组件。</p><p class="note">MP4 / M4V / MOV / MKV / AVI / WMV / WebM<br>实际支持取决于 Windows 解码器，推荐 H.264 MP4。</p>
 <p id="pickTip" role="status">选择文件后直接加入页面库，保留原视频位置，无需复制。添加不会切换实屏。</p></div>`,
      async () => {
        if (movie) {
          if (added) {
            $('modal').close();
            $('wallDialog').close();
            pageList.show(added);
            render();
            return;
          }
          const tip = $('pickTip');
          tip.textContent = '请在 Windows 窗口选择视频，随后会检查能否播放。';
          for (const b of $('importType').children) b.disabled = true;
          // The OS dialog may stay open while the user continues editing other pages.
          let res, problem;
          try {
            const r = await fetch('/api/control', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', 'X-Flow': token },
              body: JSON.stringify({ action: 'pickVideo' }),
            });
            const data = await r.json();
            if (!r.ok) throw Error(data.error || '无法导入，请重试。');
            res = data;
            if (res.result && !pending) await refresh();
          } catch (e) {
            problem = e.message;
          }
          if (tip !== $('pickTip') || !$('modal').open) return;
          if (!res?.result) {
            tip.textContent = res
              ? '已取消选择，可以重新选择视频。'
              : problem || '无法导入，请重试。';
            for (const b of $('importType').children) b.disabled = false;
            return;
          }
          added = res.result;
          if ($('wallDialog').open) scanWall(added);
          tip.textContent = '已加入页面库 · ' + res.pages[added];
          $('ok').textContent = '切换到此页';
          return;
        }
        const title = $('filename').value.trim();
        if (!title) {
          $('filename').focus();
          return;
        }
        const res = await post({ action: 'upload', data: $('uploadPic').src.split(',')[1], title });
        $('modal').close();
        if (res) {
          if ($('wallDialog').open) scanWall(res.result);
          notify('已导入，勾选即可加入轮换');
        }
      },
      '加入页面库',
    );
    for (const b of $('importType').children)
      b.onclick = () => {
        movie = b.id === 'importVideo';
        for (const item of $('importType').children) item.setAttribute('aria-pressed', item === b);
        $('imageChoice').hidden = movie;
        $('videoChoice').hidden = !movie;
        $('ok').textContent = movie ? '选择视频并加入' : '加入页面库';
        $('ok').disabled = !movie && $('uploadPic').hidden;
      };
    $('ok').disabled = true;
    const file = $('file'),
      drop = $('imageDrop'),
      pic = $('uploadPic'),
      tip = $('filetip');
    let version = 0;
    function loadImage(f) {
      if (!f) return;
      const request = ++version;
      $('ok').disabled = !movie;
      pic.hidden = true;
      pic.removeAttribute('src');
      drop.classList.remove('ready');
      $('filename').value = '';
      const fail = (message) => {
        if (request === version && tip === $('filetip')) {
          tip.textContent = message;
          tip.classList.add('invalid');
        }
      };
      tip.classList.remove('invalid');
      if (f.size > 8388608 || !['image/png', 'image/jpeg', 'image/webp'].includes(f.type))
        return fail('请选择 8 MB 以内的 JPG、PNG 或 WebP 图片');
      tip.textContent = '正在读取图片…';
      const reader = new FileReader();
      reader.onerror = () => fail('无法读取文件，请重新选择图片');
      reader.onload = async () => {
        if (file !== $('file') || request !== version) return;
        const image = new Image();
        image.src = reader.result;
        try {
          await image.decode();
        } catch {
          return fail('无法读取图片，请检查文件格式');
        }
        if (file !== $('file') || request !== version) return;
        if (image.naturalWidth * image.naturalHeight > 24000000)
          return fail('图片超过 2400 万像素，请先缩小后再导入');
        pic.src = reader.result;
        pic.hidden = false;
        drop.classList.add('ready');
        $('filename').value = f.name.replace(/\.[^.]+$/, '').slice(0, 16);
        $('ok').disabled = false;
        tip.textContent =
          image.naturalWidth + ' × ' + image.naturalHeight + '  ·  保留完整原图，可随时重新取景';
      };
      reader.readAsDataURL(f);
    }
    drop.onclick = () => file.click();
    file.onchange = () => {
      const f = file.files[0];
      file.value = '';
      loadImage(f);
    };
    drop.ondragover = (e) => {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'copy';
      drop.classList.add('dragging');
    };
    drop.ondragleave = () => drop.classList.remove('dragging');
    drop.ondrop = (e) => {
      e.preventDefault();
      drop.classList.remove('dragging');
      loadImage(e.dataTransfer.files[0]);
    };
  };
}
