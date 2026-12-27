"""Exercise the local simulator with disposable media and no USB connection."""

import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from PIL import Image

work = Path(__file__).resolve().parent
runtime = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else work.parents[1]
exe = (
    str(runtime / "python.exe") if (runtime / "python.exe").exists() else sys.executable
)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    folder = root / "我的素材"
    sub = folder / "子目录"
    sub.mkdir(parents=True)
    shutil.copyfile(runtime / "flowscreen/desktop/web/glass.mp4", sub / "播放.mp4")
    im = Image.new("RGB", (900, 300), "#5588ee")
    im.paste("red", (0, 0, 200, 300))
    im.paste("lime", (700, 0, 900, 300))
    im.save(folder / "蓝色.png")
    Image.new("RGB", (180, 270), "#22aa77").save(sub / "绿色.JPG")
    (folder / "nonvideo.txt").write_text("xx")
    env = {
        **os.environ,
        "FLOWSCREEN_DESKTOP_HOME": str(root / "data"),
        "TEST_MATERIALS": str(folder),
        "FLOWSCREEN_MAP_SUFFIX": "." + uuid.uuid4().hex,
    }
    cmd = """import os
from flowscreen.desktop import materials,localvideo
from flowscreen.desktop.__main__ import preview
localvideo.choose=lambda **kw:os.environ['TEST_MATERIALS']
materials.installed=lambda:False
preview(0)"""
    proc = subprocess.Popen(
        [exe, "-B", "-c", cmd], env=env, cwd=runtime, stdout=subprocess.PIPE, text=True
    )
    try:
        from concurrent.futures import ThreadPoolExecutor

        pool = ThreadPoolExecutor(max_workers=1)
        try:
            url = pool.submit(proc.stdout.readline).result(timeout=25).split()[-1]
        finally:
            pool.shutdown(wait=False)
        assert url.startswith("http://127.0.0.1:") and ":17863/" not in url
        subprocess.run(
            ["node", str(work / "editor.cjs"), url, str(folder)],
            timeout=100,
            check=True,
        )
    finally:
        proc.terminate()
        proc.wait()
