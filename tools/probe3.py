"""探针3：用 LVM_SETICONSPACING 把吸附网格改小，测试能否获得像素级自由定位。"""
import sys, os, time, ctypes
import ctypes.wintypes as wt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons, user32, LVM_FIRST

LVM_SETICONSPACING = LVM_FIRST + 49   # 0x1031

d = DesktopIcons()
print("spacing before:", d.spacing(), "count:", d.count())
snap = d.snapshot()
t = snap[0]
x0, y0 = t["x"], t["y"]
print("item0:", t)

# 备份整个布局到内存
before_all = [(it["i"], it["x"], it["y"]) for it in snap]

# 设置 1x1 间距
lv = d.lv
user32.SendMessageW(lv, LVM_SETICONSPACING, 0, (1 << 16) | 1)
time.sleep(0.3)
print("spacing after set(1,1):", d.spacing())
print("item0 pos now:", d.pos_of(0))

d.set_pos(0, x0 + 7, y0 + 5)
time.sleep(0.12)
p = d.pos_of(0)
print("move +7+5 ->", p, "delta", (p[0] - x0, p[1] - y0))

d.set_pos(0, x0 + 33, y0 + 21)
time.sleep(0.12)
p2 = d.pos_of(0)
print("move +33+21 ->", p2, "delta", (p2[0] - x0, p2[1] - y0))

# 还原
for i, x, y in before_all:
    d.set_pos(i, x, y)
time.sleep(0.1)
user32.SendMessageW(lv, LVM_SETICONSPACING, 0, (100 << 16) | 76)
time.sleep(0.2)
print("spacing restored:", d.spacing())
print("item0 restored:", d.pos_of(0), "expected", (x0, y0))
d.close()