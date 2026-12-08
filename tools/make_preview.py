"""把 demo 截图拼成一张效果预览图（交付用）。"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_B = "C:/Windows/Fonts/msyhbd.ttc"

PANELS = [
    ("01_idle", "① 引力跟随", "小球跟着鼠标跑，靠近的图标被引力牵动、环绕、点亮准星"),
    ("02_vortex", "② 奇点收缩（握拳）", "图标被吸进奇点，绕成三层反向旋转的星系"),
    ("03_burst", "③ 星爆扩散（张开）", "冲击波荡开，图标四散，缩放到 1.2 倍"),
    ("04_push", "④ 脉冲推移（方向键）", "整片图标朝一个方向涌过去，松手弹回原位"),
]


def font(size: int, bold: bool = False):
    for p in ((FONT_B if bold else FONT), FONT):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def rounded(im: Image.Image, r: int) -> Image.Image:
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=r, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def main() -> None:
    PW, PH = 700, 386          # 单幅面板
    GAP, MARGIN = 26, 40
    TITLE_H, CAP_H, FOOT_H = 108, 62, 66
    W = MARGIN * 2 + PW * 2 + GAP
    H = MARGIN + TITLE_H + (PH + CAP_H) * 2 + GAP + FOOT_H

    canvas = Image.new("RGBA", (W, H), (8, 12, 22, 255))
    # 背景：竖向渐变 + 一层柔光（画在 L 蒙版上再上色，避免 RGBA 直接画出现色带）
    grad = Image.new("RGB", (1, H))
    gd = ImageDraw.Draw(grad)
    for y in range(H):
        k = y / max(1, H - 1)
        gd.point((0, y), fill=(int(12 - 5 * k), int(20 - 8 * k), int(36 - 14 * k)))
    canvas = grad.resize((W, H)).convert("RGBA")

    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    steps = 40
    for i in range(steps, 0, -1):
        r = max(W, H) * 0.75 * i / steps
        md.ellipse([W * 0.5 - r, 90 - r * 0.62, W * 0.5 + r, 90 + r * 0.62],
                   fill=int(30 * (1 - i / steps) ** 1.2))
    mask = mask.filter(ImageFilter.GaussianBlur(50))
    glow = Image.new("RGBA", (W, H), (34, 132, 190, 0))
    glow.putalpha(mask)
    canvas = Image.alpha_composite(canvas, glow)
    d = ImageDraw.Draw(canvas)

    d.text((MARGIN, MARGIN - 4), "图标风暴", font=font(44, True), fill=(238, 252, 255))
    d.text((MARGIN + 190, MARGIN + 14), "ICONSTORM", font=font(22), fill=(62, 240, 255))
    d.text((MARGIN, MARGIN + 62), "桌面图标控制器 · 鼠标桌宠 + 摄像头手势 · 关闭后图标原样归位",
           font=font(17), fill=(150, 200, 222))

    for idx, (tag, cap, sub) in enumerate(PANELS):
        col, row = idx % 2, idx // 2
        x = MARGIN + col * (PW + GAP)
        y = MARGIN + TITLE_H + row * (PH + CAP_H + GAP)
        src = Image.open(os.path.join(ROOT, f".demo_{tag}.png")).convert("RGB")
        shot = src.crop((0, 0, 1920, 1060)).resize((PW, PH), Image.LANCZOS)
        card = rounded(shot, 12)
        canvas.alpha_composite(card, (x, y))
        d.rounded_rectangle([x, y, x + PW - 1, y + PH - 1], radius=12,
                            outline=(58, 200, 230, 170), width=2)
        d.text((x + 2, y + PH + 10), cap, font=font(21, True), fill=(210, 246, 255))
        d.text((x + 2, y + PH + 38), sub, font=font(14), fill=(132, 178, 200))

    fy = H - FOOT_H + 14
    d.line([(MARGIN, fy - 10), (W - MARGIN, fy - 10)], fill=(38, 90, 120, 200), width=1)
    d.text((MARGIN, fy), "鼠标移动 = 桌宠跟随　·　F 握拳　·　O 张开　·　方向键 推移　·　空格 脉冲　·　轻点图标 打开　·　ESC 退出并还原",
           font=font(16), fill=(120, 210, 235))

    out = os.path.join(ROOT, "效果预览.png")
    canvas.convert("RGB").save(out, quality=95)
    print("已保存", out, canvas.size)


if __name__ == "__main__":
    main()