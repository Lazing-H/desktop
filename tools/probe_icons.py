"""诊断脚本：读取桌面图标，做一次 移动 -> 读回 -> 还原 的安全往返测试。"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons

d = DesktopIcons()
print("listview:", hex(d.lv), "pid:", d.pid)
print("count:", d.count(), "spacing:", d.spacing(), "origin:", d.client_origin(), "rect:", d.window_rect())
snap = d.snapshot()
for it in snap[:12]:
    print("  ", it)
print("... total", len(snap))

# —— 往返测试：把 0 号图标右移 7px（非网格倍数），看是否被吸附/拒绝 ——
if snap:
    t = snap[0]
    x0, y0 = t["x"], t["y"]
    print("\n[probe] before:", (x0, y0))
    d.set_pos(0, x0 + 7, y0 + 5)
    time.sleep(0.12)
    p = d.pos_of(0)
    print("[probe] after +7+5:", p, "delta:", (p[0] - x0, p[1] - y0))
    d.set_pos(0, x0, y0)
    time.sleep(0.12)
    print("[probe] restored:", d.pos_of(0), "expected:", (x0, y0))
    if p == (x0, y0):
        print(">>> 结论: 坐标被冻结 —— 自动排列可能开启")
    elif (p[0] - x0, p[1] - y0) != (7, 5):
        print(">>> 结论: 坐标被网格吸附 (snap to grid 开启)")
    else:
        print(">>> 结论: 可自由定位，无需改动桌面设置")
d.close()