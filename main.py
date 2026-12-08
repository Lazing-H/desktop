"""
图标风暴 ICONSTORM — 桌面图标控制器
鼠标桌宠 + 摄像头手势，驱动桌面图标做引力跟随 / 奇点收缩 / 星爆扩散。

用法：
    runtime\\python\\python.exe main.py            正常启动
    runtime\\python\\python.exe main.py --demo     自动演示并截图（用于预览）
    runtime\\python\\python.exe main.py --no-hide  不隐藏真实图标（调试用）
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from app import config as C  # noqa: E402
from app.desktop_icons import (  # noqa: E402
    DesktopIcons, save_backup, mark_clean, clear_backup, backup_path,
)
from app.icon_assets import load_desktop_icons, desktop_icon_size, open_item  # noqa: E402
from app.overlay import Overlay  # noqa: E402
from app.scene import Scene  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]

SW_HIDE, SW_SHOW = 0, 5
VK_ESCAPE, VK_SPACE = 0x1B, 0x20
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28

STATE_FILE = os.path.join(HERE, ".running.json")


def ensure_output() -> None:
    """pythonw 启动时没有控制台，print 和报错都要落到日志里，方便排查。"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        f = open(os.path.join(HERE, "运行日志.txt"), "w", encoding="utf-8", buffering=1)
        sys.stdout = f
        sys.stderr = f
    except Exception:
        pass


ensure_output()


def key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def cursor_pos() -> tuple[int, int]:
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


# ---------------------------------------------------------------- 命中桌面
class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.WindowFromPoint.argtypes = [_POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND

DESKTOP_CLASSES = {"Progman", "WorkerW", "SHELLDLL_DefView", "SysListView32"}
TASKBAR_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def over_desktop(x: int, y: int) -> bool:
    """光标下面是不是桌面（而不是某个窗口/任务栏）。"""
    h = user32.WindowFromPoint(_POINT(x, y))
    for _ in range(8):
        if not h:
            break
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        if buf.value in DESKTOP_CLASSES:
            return True
        if buf.value in TASKBAR_CLASSES:
            return False
        h = user32.GetParent(h)
    return False


# ---------------------------------------------------------------- 状态保护
def recover_if_needed() -> None:
    """上次异常退出时图标可能还是隐藏的，这里先恢复。"""
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        st = {}
    try:
        d = DesktopIcons()
        if st.get("icons_hidden", st.get("hidden")):
            user32.ShowWindow(d.lv, SW_SHOW)
        d.close()
    except Exception:
        pass
    try:
        os.remove(STATE_FILE)
    except Exception:
        pass


def write_state(d: DesktopIcons, hidden: bool) -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "icons_hidden": hidden,
                       "lv": int(d.lv), "time": time.strftime("%F %T")}, f)
    except Exception:
        pass


# ---------------------------------------------------------------- 主程序
class App:
    def __init__(self, hide_icons: bool = True, camera: bool = True, demo: bool = False):
        self.demo = demo
        self.hide_icons = hide_icons
        self.d = DesktopIcons()
        self.snap = self.d.snapshot()
        save_backup(HERE, self.snap, (self.d.window_rect()[2], self.d.window_rect()[3]))

        icon_px = max(32, min(64, desktop_icon_size(48)))
        self.icon_px = icon_px
        names = [it["name"] for it in self.snap]
        assets = load_desktop_icons(names, size=C.SPRITE_BASE)

        items = []
        for s, a in zip(self.snap, assets):
            items.append({"i": s["i"], "name": s["name"], "x": s["x"], "y": s["y"], "img": a["img"]})

        self.ov = Overlay(topmost=C.OVERLAY_TOPMOST)
        self.scene = Scene(self.ov, items, icon_px)
        cx, cy = cursor_pos()
        self.scene.pet.x = self.scene.pet.tx = cx
        self.scene.pet.y = self.scene.pet.ty = cy

        if hide_icons:
            user32.ShowWindow(self.d.lv, SW_HIDE)
            write_state(self.d, True)

        self.gestures = None
        if camera:
            try:
                from app.gestures import GestureThread
                self.gestures = GestureThread()
                self.gestures.start()
            except Exception as e:
                print("[手势] 摄像头模式不可用：", e)
                self.gestures = None

        self.running = True
        self._prev_keys = set()
        self._g_prev = None
        self._kb_active = False
        self._space_prev = False
        self._c_prev = False
        self._lbtn = False
        self._press = None
        self._opened_at = 0.0
        self.frames = 0
        self.fps = 60.0
        self._fps_t = time.perf_counter()

    # -------------------------------------------------- 输入
    def poll_input(self, dt: float) -> None:
        sc = self.scene
        if self.gestures:
            g, src = self.gestures.state()
            if g != self._g_prev:
                sc.set_gesture(g if g else "release", src)
                self._g_prev = g
        held = set()
        if key_down(0x46):   # F 握拳
            held.add("fist")
        if key_down(0x4F):   # O 张开
            held.add("open")
        for vk, name in ((VK_LEFT, "left"), (VK_RIGHT, "right"),
                         (VK_UP, "up"), (VK_DOWN, "down")):
            if key_down(vk):
                held.add(name)
        new = held - self._prev_keys
        self._prev_keys = held
        for h in new:
            sc.set_gesture(h, "键盘")
        if not held and self._prev_keys is not None and self._kb_active:
            sc.set_gesture("release", "键盘")
        self._kb_active = bool(held)
        if key_down(VK_SPACE) and not self._space_prev:
            cx, cy = cursor_pos()
            sc.pulse(cx, cy)
        self._space_prev = key_down(VK_SPACE)
        if key_down(0x43) and self.gestures and not self._c_prev:  # C 开关摄像头
            self.gestures.toggle()
        self._c_prev = key_down(0x43)

        # 轻点图标 -> 打开（图标被接管后仍能双击启动程序）
        if C.CLICK_TO_OPEN and not self.demo:
            self._poll_click()

    def _poll_click(self) -> None:
        down = key_down(0x01)
        x, y = cursor_pos()
        now = time.perf_counter()
        if down and not self._lbtn:
            self._press = (x, y, now)
        elif not down and self._lbtn and self._press:
            px, py, pt = self._press
            quick = (now - pt) * 1000 < C.QUICK_CLICK_MS
            still = abs(x - px) <= C.CLICK_SLOP and abs(y - py) <= C.CLICK_SLOP
            if quick and still:
                self._open_at(x, y)
            self._press = None
        self._lbtn = down

    def _open_at(self, x: int, y: int) -> None:
        if not over_desktop(x, y):
            return
        sc = self.scene
        lx, ly = x - self.ov.x, y - self.ov.y
        best, bd = None, 1e9
        for s in sc.sprites:
            r = max(20.0, self.icon_px * s.scale / 2 + 6)
            dd = ((lx - s.x) ** 2 + (ly - s.y) ** 2) ** 0.5
            if dd < r and dd < bd:
                best, bd = s, dd
        if best is None:
            return
        if open_item(best.name):
            self._opened_at = time.perf_counter()
            sc.pulse(best.x, best.y)

    # -------------------------------------------------- 主循环
    def step(self, dt: float) -> None:
        cx, cy = cursor_pos()
        self.scene.update(dt, (cx, cy), self.fps)
        self.scene.draw()
        self.ov.commit()

    def loop(self, seconds: float | None = None, on_frame=None) -> None:
        t_start = time.perf_counter()
        last = t_start
        target = 1.0 / C.TARGET_FPS
        while self.running:
            now = time.perf_counter()
            dt = min(now - last, C.MAX_DT)
            last = now
            self.poll_input(dt)
            self.step(dt)

            self.frames += 1
            if now - self._fps_t > 0.4:
                self.fps = self.frames / (now - self._fps_t)
                self.frames = 0
                self._fps_t = now

            if on_frame:
                on_frame(time.perf_counter() - t_start)
            if seconds is not None and time.perf_counter() - t_start > seconds:
                break
            if key_down(VK_ESCAPE):
                break
            rest = target - (time.perf_counter() - now)
            if rest > 0:
                time.sleep(rest)

    # -------------------------------------------------- 收尾
    def shutdown(self) -> None:
        try:
            sc = self.scene
            sc.exiting = True
            sc.mode = sc.IDLE
            sc.push_amp = 0.0
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 0.55:
                dt = 1 / 60
                sc.update(dt, cursor_pos(), self.fps)
                sc.draw()
                self.ov.commit()
                time.sleep(dt * 0.8)
        except Exception:
            pass
        try:
            self.ov.clear()
            self.ov.commit()
        except Exception:
            pass
        try:
            self.d.restore(self.snap)
        except Exception:
            pass
        try:
            user32.ShowWindow(self.d.lv, SW_SHOW)
        except Exception:
            pass
        try:
            if self.gestures:
                self.gestures.stop()
        except Exception:
            pass
        try:
            self.ov.close()
        except Exception:
            pass
        try:
            mark_clean(HERE)
            if os.path.exists(STATE_FILE):
                os.remove(STATE_FILE)
        except Exception:
            pass
        try:
            self.d.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 演示模式
def run_demo(app: App) -> None:
    """自动跑一遍特效并截图，用于预览效果。"""
    from PIL import ImageGrab

    shots = []

    def grab(tag: str) -> None:
        try:
            img = ImageGrab.grab(all_screens=True)
            p = os.path.join(HERE, f".demo_{tag}.png")
            img.save(p)
            shots.append((tag, p))
        except Exception as e:
            print("截图失败", e)

    # 让宠物停在图标旁边，便于取景
    x, y = app.scene.centroid
    app.scene.pet_lock = (x + 400, y + 300)
    app.scene.pet.x, app.scene.pet.y = app.scene.pet_lock
    app.scene.pet.tx, app.scene.pet.ty = app.scene.pet_lock
    for _ in range(30):
        app.step(1 / 60)
    grab("01_idle")

    app.scene.set_gesture("fist", "演示")
    for _ in range(62):
        app.step(1 / 60)
    grab("02_vortex")

    app.scene.set_gesture("open", "演示")
    for _ in range(14):
        app.step(1 / 60)
    grab("03_burst")

    for _ in range(70):
        app.step(1 / 60)
    app.scene.set_gesture("right", "演示")
    app.scene.set_gesture("right", "演示")
    for _ in range(10):
        app.step(1 / 60)
    grab("04_push")

    for _ in range(45):
        app.step(1 / 60)
    grab("05_return")
    print("截图：", [p for _, p in shots])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="自动演示并截图")
    ap.add_argument("--no-hide", action="store_true", help="不隐藏真实桌面图标")
    ap.add_argument("--no-camera", action="store_true", help="不启用摄像头")
    ap.add_argument("--seconds", type=float, default=None)
    args = ap.parse_args(argv)

    # 单实例：重复启动会抢同一个叠加层、把还原搞乱
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "IconStorm_SingleInstance_v1")
    if mutex and ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        print("「图标风暴」已经在运行了，请先在那边按 ESC 退出。")
        return 1

    recover_if_needed()

    app = None

    def _sig(signum, frame):
        if app:
            app.running = False

    for s in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(s, _sig)
        except Exception:
            pass

    try:
        app = App(hide_icons=not args.no_hide,
                  camera=not args.no_camera and not args.demo,
                  demo=args.demo)
        if args.demo:
            run_demo(app)
        else:
            app.loop(seconds=args.seconds)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("运行出错：", e)
        return 1
    finally:
        if app:
            app.shutdown()
    print("已退出，桌面图标已恢复。")
    return 0


if __name__ == "__main__":
    sys.exit(main())