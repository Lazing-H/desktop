"""探针4：验证 (a) 隐藏/恢复桌面图标视图 (b) 抓取每个图标的位图。"""
import sys, os, time, ctypes
import ctypes.wintypes as wt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons, user32

SW_HIDE, SW_SHOW = 0, 5
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]

d = DesktopIcons()
lv = d.lv
print("visible before:", bool(user32.IsWindowVisible(lv)))
user32.ShowWindow(lv, SW_HIDE)
time.sleep(0.4)
print("visible after hide:", bool(user32.IsWindowVisible(lv)))
user32.ShowWindow(lv, SW_SHOW)
time.sleep(0.4)
print("visible after show:", bool(user32.IsWindowVisible(lv)))
print("spacing still:", d.spacing(), "count:", d.count())

print("done")