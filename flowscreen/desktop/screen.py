from PIL import Image, ImageDraw, ImageFont


def card(sample):
    n, title, phase, steps, mins, pct, stamp = sample[:7]
    alert = sample[7] if len(sample) > 7 else None
    im = Image.new("RGB", (480, 480), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def text(x, y, s, size, clr, style="en", limit=440, anchor="lm"):
        f = ImageFont.truetype(
            ""
            + {"en": "bahnschrift.ttf", "zh": "msyh.ttc", "bold": "msyhbd.ttc"}[style],
            size,
        )
        if d.textlength(s, font=f) > limit:
            while len(s) > 1 and d.textlength(s + "…", font=f) > limit:
                s = s[:-1]
            s += "…"
        d.text((x, y), s, font=f, fill=clr, anchor=anchor)

    ink = "#f3f6fb"
    dim = "#9daec0"
    aqua = "#79ecda" if n else "#9db6d5"
    if alert:
        kind = alert["kind"]
        label, color, hint = {
            "answer": ("等你回答", "#FFC778", "请回 Codex 回复"),
            "confirm": ("等你确认", "#FFC778", "请回 Codex 确认"),
            "approval": ("待审批", "#FFB462", "请回 Codex 审批"),
            "done": ("本轮完成", "#65E9BD", "可查看结果"),
            "failed": ("任务失败", "#FF8C86", "请查看详情"),
            "stopped": ("已中断", "#B4C5DF", "任务已停止"),
        }[kind]
        total = alert["total"]
        d.rounded_rectangle((36, 160, 66, 190), radius=9, fill=color)
        if kind == "done":
            d.line(
                [(43, 175), (49, 181), (60, 169)],
                fill="#07221F",
                width=3,
                joint="curve",
            )
        elif kind == "stopped":
            d.rectangle((46, 170, 56, 180), fill="#12242D")
        else:
            d.rounded_rectangle((49, 166, 53, 177), radius=2, fill="#221909")
            d.ellipse((49, 180, 53, 184), fill="#221909")
        text(78, 175, label, 24, color, "bold", 160)
        if total > 1:
            text(
                280,
                175,
                str(alert["index"]) + " / " + str(total),
                16,
                dim,
                "en",
                67,
                "rm",
            )
        text(36, 226, title, 25, ink, "bold", 246)
        text(37, 267, alert["when"] + "   ·   " + hint, 16, "#BBCBDD", "zh", 249)
        text(37, 302, "CODEX   /   " + (str(n) + " ACTIVE" if n else "IDLE"), 15, dim)
    else:
        d.ellipse((38, 167, 47, 176), fill=aqua)
        text(57, 173, "CODEX   /   " + (str(n) + " ACTIVE" if n else "IDLE"), 18, aqua)
        text(36, 218, title, 26, ink, "bold", 250)
        if n:
            text(37, 266, phase, 18, "#b9cfe2", "zh", 245)
            text(37, 300, f"{mins} min    /    {steps} 次操作", 16, dim, "zh", 245)
        else:
            text(37, 266, phase or "等待下一项任务", 18, dim, "zh", 250)
    d.line((301, 166, 301, 300), fill="#263741", width=2)
    text(382, 171, "本周剩余", 17, dim, "zh", 140, "mm")
    text(382, 222, "--" if pct is None else str(pct) + "%", 46, ink, "en", 148, "mm")
    d.rounded_rectangle((326, 257, 438, 262), 2, fill="#28353f")
    if pct:
        d.rounded_rectangle(
            (326, 257, 326 + round(112 * pct / 100), 262),
            2,
            fill="#73decf" if pct >= 20 else "#ffb681",
        )
    text(382, 295, ("更新 " + stamp) if stamp else "暂无数据", 15, dim, "zh", 136, "mm")
    return im
