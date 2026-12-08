"""应急还原：把桌面图标重新显示出来，并按备份恢复坐标。

什么时候用：
  · 程序异常退出 / 电脑突然重启，桌面上“看不到图标”了
  · 双击“恢复图标.bat”即可（本脚本就是它调用的）

做的事：
  1. 找到桌面图标列表并 ShowWindow(SW_SHOW)（隐藏是可逆的）
  2. 读取 .icon_positions.json，把每个图标 set 回启动时的坐标
  3. 删掉 .running.json，避免下次启动重复处理
"""
from __future__ import annotations

import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from app.desktop_icons import DesktopIcons, load_backup  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
SW_SHOW = 5


def main() -> int:
    print("=" * 46)
    print(" 图标风暴 · 桌面还原工具")
    print("=" * 46)
    try:
        d = DesktopIcons()
    except Exception as e:
        print("找不到桌面图标列表：", e)
        print("如果桌面显示正常，就不用管这个脚本。")
        return 1

    try:
        user32.ShowWindow(d.lv, SW_SHOW)
        print("已重新显示桌面图标。")
    except Exception as e:
        print("显示图标失败：", e)

    bak = load_backup(ROOT)
    if bak and bak.get("items"):
        n = 0
        for it in bak["items"]:
            try:
                d.set_pos(it["i"], it["x"], it["y"])
                n += 1
            except Exception:
                pass
        print(f"已按备份恢复 {n} 个图标的位置（备份时间 {bak.get('time', '未知')}）。")
    else:
        print("没有找到坐标备份，图标位置保持系统当前状态。")

    try:
        n = d.count()
        sp = d.spacing()
        print(f"当前桌面共 {n} 个图标，网格 {sp[0]}x{sp[1]}。")
    except Exception:
        pass

    st = os.path.join(ROOT, ".running.json")
    if os.path.exists(st):
        try:
            os.remove(st)
        except Exception:
            pass
    d.close()
    print("完成。")
    return 0


if __name__ == "__main__":
    code = 0
    try:
        code = main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("出错了：", e)
        code = 1
    input("\n按回车关闭窗口…")
    sys.exit(code)