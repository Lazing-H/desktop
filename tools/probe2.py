"""探针2：检查 listview 样式，尝试临时清除 LVS_AUTOARRANGE 后再定位。"""
import sys, os, time, ctypes
import ctypes.wintypes as wt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons, user32

GWL_STYLE = -16
LVS_AUTOARRANGE = 0x0100
LVS_ALIGNLEFT = 0x0800

get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
get_long.argtypes = [wt.HWND, ctypes.c_int]
get_long.restype = ctypes.c_ssize_t
set_long.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
set_long.restype = ctypes.c_ssize_t

d = DesktopIcons()
style = int(get_long(d.lv, GWL_STYLE))
print("style = 0x%08X" % style)
print("  LVS_AUTOARRANGE:", bool(style & LVS_AUTOARRANGE))
print("  LVS_ALIGNLEFT  :", bool(style & LVS_ALIGNLEFT))
print("  LVS_ALIGNTOP   :", not bool(style & LVS_ALIGNLEFT))

snap = d.snapshot()
t = snap[0]
x0, y0 = t["x"], t["y"]
print("\nitem0", t)

# 1) 先清掉 LVS_AUTOARRANGE
new_style = style & ~LVS_AUTOARRANGE
set_long(d.lv, GWL_STYLE, new_style)
check = int(get_long(d.lv, GWL_STYLE))
print("after clear -> 0x%08X (auto arrange=%s)" % (check, bool(check & LVS_AUTOARRANGE)))

for trial in [(7, 5), (60, 40)]:
    d.set_pos(0, x0 + trial[0], y0 + trial[1])
    time.sleep(0.1)
    p = d.pos_of(0)
    print("  move %s -> %s  delta=%s" % (trial, p, (p[0] - x0, p[1] - y0)))
    d.set_pos(0, x0, y0)
    time.sleep(0.1)
    print("  restore -> %s" % (d.pos_of(0),))

# 还原样式
set_long(d.lv, GWL_STYLE, style)
print("style restored -> 0x%08X  pos=%s" % (int(get_long(d.lv, GWL_STYLE)) & 0xFFFFFFFF, d.pos_of(0)))
d.close()