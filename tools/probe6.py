import sys, os, ctypes
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons
from app import icon_assets as ia

d = DesktopIcons()
for which in (0, 1, 2, 4):
    p = ia._imagelist(which)
    print("list", which, "handle", p, "count", ia._imagelist_count(p) if p else None)

for i in range(3):
    idx = ia._get_item_image_index(d, i)
    print("item", i, d.name_of(i), "image index", idx)

p = ia._imagelist(2)
for idx in range(3):
    h = ia._imagelist_icon(p, ia._get_item_image_index(d, idx))
    print("hicon", idx, h)
    if h:
        img = ia.hicon_to_image(h, 64)
        print("  extrema", img.getchannel("A").getextrema())
d.close()