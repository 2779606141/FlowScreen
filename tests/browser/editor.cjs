const { chromium } = require('playwright'),
  assert = require('node:assert/strict'),
  fs = require('fs'),
  path = require('path');
(async () => {
  const b = await chromium.launch({
    channel: process.env.FLOWSCREEN_BROWSER || 'msedge',
    headless: true,
  });
  const p = await b.newPage({ viewport: { width: 1430, height: 968 } });
  const dir = process.argv[3],
    errors = [];
  try {
    const click = async (id) => {
      await p.click('#' + id);
      await sync();
    };
    const change = async (id) => {
      await p.locator('.row[data-id="' + id + '"] .choose').click();
      await sync();
      await p.waitForFunction((id) => selected === id, id);
    };
    const begin = async () => {
      await click('layoutOpen');
      await p.waitForSelector('#layoutSave');
    };
    p.on('pageerror', (e) => {
      errors.push(e.message);
      console.log('pageerror', e.message.slice(0, 160));
    });
    p.on('response', (r) => {
      if (r.status() >= 400) errors.push([r.url().split('?')[0], r.status()]);
    });
    p.setDefaultTimeout(12000);
    const sync = () =>
      p.waitForFunction(
        () => !pending && state && state.online === 'simulator' && state.generation === state.ack,
      );
    const spec = () => p.evaluate(() => layoutSpec());
    const visible = async () => {
      const s = await spec();
      return s.order
        .filter((k) => s.layers[k].on)
        .sort()
        .join(',');
    };
    const item = (name) => p.locator('.wallPick').filter({ hasText: name });
    async function add(name) {
      await item(name).click();
      assert.equal(await p.locator('#materialFit,#materialLayout').count(), 0);
      await p.click('#addWall');
      await p.waitForFunction(() => $('addWall').textContent === '切换到此页');
      await sync();
      await p.click('#addWall');
      await sync();
      await p.waitForFunction(() => inLayout() && $('layoutFrame').naturalWidth === 480);
      assert.equal(await visible(), 'media');
      assert.equal((await spec()).fit, 'cover');
      await begin();
      return await p.evaluate(() => selected);
    }
    await p.goto(process.argv[2]);
    await sync();
    await change('glass');
    await begin();
    await p.selectOption('#layerAdd', 'date');
    await sync();
    assert((await visible()).includes('date'));
    await change('multi');
    await begin();
    await click('layoutSave');
    await p.waitForSelector('#sceneGrid');
    await p.locator('#sceneGrid button').nth(1).click();
    await p.waitForSelector('#backToLive');
    await click('backToLive');
    await p.waitForSelector('#layoutFrame');
    await change('glass');
    assert((await visible()).includes('date'));
    await click('layoutCancel');
    assert.equal(await spec(), undefined);
    if (await p.evaluate(() => !!state.pages.music)) {
      await change('music');
      await begin();
      await p.click('[data-lyrics=off]');
      await sync();
      await click('layoutCancel');
      assert(await p.isHidden('#layoutPane'));
    }
    console.log('classic, switching, multi scene OK');
    await p.click('#workshop');
    await p.click('#pickFolder');
    const first = await add('蓝色');
    console.log('plain OK');
    const presets = await p.evaluate(() => state.layoutPresets);
    for (const [id, entry] of Object.entries(presets)) {
      const button = p.locator('[data-preset="' + id + '"]');
      assert.equal(await button.innerText(), entry.name);
      await button.click();
      await sync();
      assert.equal(await visible(), Object.keys(entry.layers).sort().join(','));
      assert.equal((await spec()).height, entry.height);
    }
    await p.click('[data-preset=plain]');
    await sync();
    console.log('discovered media presets OK', Object.keys(presets));
    const pixels = (all) =>
      p.waitForFunction((full) => {
        let c = document.createElement('canvas');
        c.width = c.height = 480;
        let ctx = c.getContext('2d');
        ctx.drawImage($('layoutFrame'), 0, 0);
        let a = ctx.getImageData(9, 240, 1, 1).data,
          b = ctx.getImageData(469, 240, 1, 1).data;
        return full ? a[0] > 200 && b[1] > 200 : a[2] > 180 && b[2] > 180;
      }, all);
    await pixels(false);
    await p.hover('#layoutFrame');
    for (let i = 0; i < 15; i++) {
      await p.mouse.wheel(0, 100);
      await p.waitForTimeout(42);
    }
    await sync();
    await pixels(true);
    assert.equal((await spec()).zoom, 33);
    await p.click('[data-fit=cover]');
    await sync();
    await pixels(false);
    await p.click('[data-fit=contain]');
    await sync();
    await pixels(true);
    console.log('wheel and complete framing OK');
    await p.click('[data-preset=full]');
    await sync();
    assert.equal(await visible(), 'clock,date,media');
    await p.click('[data-preset=band]');
    await sync();
    assert.equal(await visible(), 'clock,cpu,gpu,media');

    assert.equal(await p.locator('#layoutCopy').count(), 0);
    assert.equal((await spec()).height, 100);
    assert.equal((await spec()).fit, 'cover');
    await p.waitForFunction(() => {
      let c = document.createElement('canvas');
      c.width = c.height = 480;
      let ctx = c.getContext('2d');
      ctx.drawImage($('layoutFrame'), 0, 0);
      return [4, 240, 465].every((y) => ctx.getImageData(7, y, 1, 1).data[2] > 160);
    });

    await p.click('[data-frame=strip]');
    await sync();
    assert.equal((await spec()).height, 40);
    await p.click('[data-color="#123e3a"]');
    await sync();
    assert.equal((await spec()).background, '#123e3a');
    const setRange = async (id, v) => {
      await p.locator('#layer-' + id).evaluate((e, n) => {
        e.value = n;
        e.dispatchEvent(new Event('change'));
      }, v);
      await sync();
    };
    await setRange('size', 47);
    await setRange('height', 82);
    let a = await spec();
    assert.equal(a.height, 82);
    assert.equal(a.layers.media.size, 47);
    await p.waitForFunction(() => {
      let c = document.createElement('canvas');
      c.width = c.height = 480;
      let ctx = c.getContext('2d');
      ctx.drawImage($('layoutFrame'), 0, 0);
      const rgb = (x, y) => ctx.getImageData(x, y, 1, 1).data;
      return rgb(90, 240)[1] > 47 && rgb(90, 240)[2] < 75 && rgb(165, 170)[2] > 160;
    });

    await p.click('[data-preset=plain]');
    await sync();
    await p.selectOption('#layerAdd', 'date');
    await sync();
    assert.equal(await visible(), 'date,media');
    await p.click('[data-layer=media]');
    await setRange('size', 58);
    await setRange('height', 78);
    await p.click('[data-color="#222454"]');
    await sync();
    await p.click('#saveStyle');
    await p.fill('#templateName', '我的日期');
    await p.click('#ok');
    await sync();
    await p.waitForSelector('#useStyle');
    await click('layoutSave');
    await p.waitForSelector('#overview');
    assert(await p.isHidden('#layoutPane'));
    await p.reload();
    await sync();
    assert.equal((await spec()).height, 78);
    assert(await p.isHidden('#layerBox'));
    await begin();
    await p.click('#layoutDefault');
    await click('ok');
    assert.equal(await visible(), 'media');
    await click('layoutUndo');
    assert.equal((await spec()).height, 78);
    await p.click('[data-preset=band]');
    await sync();
    await click('layoutCancel');
    assert.equal((await spec()).height, 78);
    assert.equal(await visible(), 'date,media');
    await p.setViewportSize({ width: 385, height: 810 });
    await begin();
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await click('layoutCancel');
    await p.setViewportSize({ width: 1430, height: 968 });
    console.log('save reload reset undo cancel and mobile OK');
    await p.click('#workshop');
    const second = await add('播放');
    assert.notEqual(first, second);
    await p.click('#useStyle');
    await sync();
    assert.equal(await visible(), 'date,media');
    let s = await spec();
    assert.equal(s.height, 78);
    assert.equal(s.layers.media.size, 58);
    assert.equal(s.background, '#222454');
    assert.equal(s.source, second);
    assert.equal(s.fit, 'cover');
    console.log('reusable style OK');
    await p.click('#layoutUndo');
    await sync();
    assert.equal(await visible(), 'media');
    await click('layoutCancel');
    await p.reload();
    await sync();
    await begin();
    await p.click('#useStyle');
    await sync();
    assert.equal(await visible(), 'date,media');
    await p.click('#deleteStyle');
    await p.click('#ok');
    await sync();
    assert.equal(await visible(), 'date,media');
    assert(await p.isHidden('#customStyles'));
    await click('layoutSave');
    await change(first);
    assert.equal((await spec()).height, 78);
    await change(second);
    assert.equal((await spec()).height, 78);
    await p.click('#workshop');
    await p.click('#import');
    assert.equal(await p.locator('#fit,#imageLayout').count(), 0);
    const data = fs.readFileSync(path.join(dir, '子目录', '绿色.JPG')).toString('base64');
    await p.locator('#imageDrop').evaluate((b, data) => {
      const dt = new DataTransfer();
      dt.items.add(
        new File([Uint8Array.from(atob(data), (x) => x.charCodeAt(0))], '绿色.JPG', {
          type: 'image/jpeg',
        }),
      );
      b.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
    }, data);
    await p.waitForSelector('#uploadPic');
    await p.click('#ok');
    await p.waitForFunction(() => wallChoice?.name === '绿色');
    await p.click('#addWall');
    await sync();
    assert.equal(await visible(), 'media');
    assert(await p.isHidden('#layoutPane'));
    console.log('undo, reload, remove, manual OK', errors);
    assert.deepEqual(errors, []);
  } catch (e) {
    console.log(
      await p.evaluate(() => [
        document.querySelector('#wallCount')?.textContent,
        document.querySelector('#wallAction')?.textContent,
        document.querySelector('#toast')?.textContent,
        selected,
      ]),
      errors,
    );
    throw e;
  } finally {
    await b.close();
  }
})();
