"""探针5：抓取所有桌面图标位图，拼成对照图检查质量。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons
from app.icon_assets import load_desktop_icons
from PIL import Image, ImageDraw

d = DesktopIcons()
snap = {it["i"]: it for it in d.snapshot()}
items = load_desktop_icons(d, size=64)
for it in items:
    it["x"] = snap[it["i"]]["x"]
    it["y"] = snap[it["i"]]["y"]
print("got", len(items), "icons")
for it in items[:8]:
    print(it["i"], it["name"], it["x"], it["y"], it["img"].size, it["img"].getchannel("A").getextrema())

cols = 8
cell = 80
rows = (len(items) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cell, rows * (cell + 18)), (18, 20, 26))
dr = ImageDraw.Draw(sheet)
for k, it in enumerate(items):
    cx = (k % cols) * cell
    cy = (k // cols) * (cell + 18)
    sheet.paste(it["img"], (cx + 8, cy), it["img"])
    dr.text((cx + 6, cy + cell - 4), str(it["i"]), fill=(140, 220, 255))
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp_icons.png")
sheet.save(out)
print("saved", out)
d.close()