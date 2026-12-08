"""
desktop_icons.py — 直接通过 Win32 消息操作系统桌面图标 (SysListView32)

不依赖 pywin32，全部使用 ctypes。
负责：读取图标、读取/写回坐标、探测桌面布局模式（自动排列 / 对齐网格）。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---- 常量 ----
LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_SETITEMPOSITION = LVM_FIRST + 15
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_GETITEMTEXTW = LVM_FIRST + 115
LVM_GETITEMSPACING = LVM_FIRST + 51
LVM_REDRAWITEMS = LVM_FIRST + 21

LVIF_TEXT = 0x0001
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", ctypes.c_uint),
        ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("stateMask", ctypes.c_uint),
        ("pszText", ctypes.c_void_p),
        ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_ssize_t),
        ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int),
        ("cColumns", ctypes.c_uint),
        ("puColumns", ctypes.c_void_p),
        ("piColFmt", ctypes.c_void_p),
        ("iGroup", ctypes.c_int),
    ]


user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(POINT)]
user32.IsWindow.argtypes = [wt.HWND]

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, wt.DWORD]
kernel32.VirtualAllocEx.restype = ctypes.c_void_p
kernel32.VirtualFreeEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD]
kernel32.ReadProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]
kernel32.WriteProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]

MAPVK_VK_TO_VSC = 0


def set_dpi_awareness() -> None:
    """让本进程使用物理像素坐标，避免与资源管理器坐标系错位。"""
    try:
        # PER_MONITOR_AWARE_V2 = -4
        ctx = ctypes.c_void_p(-4)
        if user32.SetProcessDpiAwarenessContext(ctx):
            return
    except Exception:
        pass
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def find_desktop_listview() -> int:
    """找到承载桌面图标的 SysListView32 句柄。"""
    progman = user32.FindWindowW("Progman", None)
    defview = 0
    if progman:
        defview = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)
    if not defview:
        # 壁纸幻灯片模式下 DefView 会被挂到 WorkerW 下
        found = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def _enum(hwnd, _):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if cls.value == "WorkerW":
                child = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
                if child:
                    found.append(child)
                    return False
            return True

        user32.EnumWindows(_enum, 0)
        defview = found[0] if found else 0
    if not defview:
        raise RuntimeError("找不到桌面图标视图 (SHELLDLL_DefView)")
    lv = user32.FindWindowExW(defview, 0, "SysListView32", None)
    if not lv:
        raise RuntimeError("找不到桌面图标列表 (SysListView32)")
    return lv


def read_reg_fflags() -> int | None:
    """读取桌面视图的 FFlags（仅用于提示判断，不作为唯一依据）。"""
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Bags\1\Desktop"
        ) as k:
            v, _ = winreg.QueryValueEx(k, "FFlags")
            return int(v)
    except Exception:
        return None


class DesktopIcons:
    """桌面图标读写封装。坐标一律使用屏幕物理像素。"""

    def __init__(self) -> None:
        set_dpi_awareness()
        self.lv = find_desktop_listview()
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(self.lv, ctypes.byref(pid))
        self.pid = pid.value
        self.hproc = kernel32.OpenProcess(
            PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION,
            False,
            self.pid,
        )
        if not self.hproc:
            raise RuntimeError("无法打开资源管理器进程（请勿以管理员身份、以普通方式重开本程序）")
        self._buf = kernel32.VirtualAllocEx(
            self.hproc, None, 8192, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE
        )
        if not self._buf:
            raise RuntimeError("VirtualAllocEx 失败")
        self._pt = POINT()
        self._read = ctypes.c_size_t(0)

    # ---------- 基础信息 ----------
    def alive(self) -> bool:
        return bool(user32.IsWindow(self.lv))

    def client_origin(self) -> tuple[int, int]:
        p = POINT(0, 0)
        user32.ClientToScreen(self.lv, ctypes.byref(p))
        return p.x, p.y

    def window_rect(self) -> tuple[int, int, int, int]:
        r = RECT()
        user32.GetWindowRect(self.lv, ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def count(self) -> int:
        return int(user32.SendMessageW(self.lv, LVM_GETITEMCOUNT, 0, 0))

    def spacing(self) -> tuple[int, int]:
        v = int(user32.SendMessageW(self.lv, LVM_GETITEMSPACING, 0, 0))
        cx = v & 0xFFFF
        cy = (v >> 16) & 0xFFFF
        return cx, cy

    def name_of(self, index: int) -> str:
        item = LVITEMW()
        text_off = ctypes.sizeof(LVITEMW) + 16
        item.mask = LVIF_TEXT
        item.iItem = index
        item.iSubItem = 0
        item.pszText = ctypes.c_void_p(self._buf + text_off)
        item.cchTextMax = 260
        kernel32.WriteProcessMemory(
            self.hproc,
            ctypes.c_void_p(self._buf),
            ctypes.byref(item),
            ctypes.sizeof(item),
            ctypes.byref(self._read),
        )
        buf = ctypes.create_string_buffer(520)
        written = ctypes.c_size_t(0)
        kernel32.WriteProcessMemory(
            self.hproc, ctypes.c_void_p(self._buf + text_off), buf, 520, ctypes.byref(written)
        )
        user32.SendMessageW(self.lv, LVM_GETITEMTEXTW, index, self._buf)
        kernel32.ReadProcessMemory(
            self.hproc, ctypes.c_void_p(self._buf + text_off), buf, 520, ctypes.byref(self._read)
        )
        return buf.raw.decode("utf-16-le", errors="ignore").split("\x00")[0]

    def pos_of(self, index: int) -> tuple[int, int]:
        """返回屏幕物理像素坐标。"""
        user32.SendMessageW(self.lv, LVM_GETITEMPOSITION, index, self._buf)
        kernel32.ReadProcessMemory(
            self.hproc, ctypes.c_void_p(self._buf), ctypes.byref(self._pt), 8, ctypes.byref(self._read)
        )
        ox, oy = self.client_origin()
        return self._pt.x + ox, self._pt.y + oy

    def set_pos(self, index: int, x: int, y: int) -> None:
        ox, oy = self.client_origin()
        cx, cy = int(x) - ox, int(y) - oy
        if cx < 0:
            cx = 0
        if cy < 0:
            cy = 0
        lparam = ((cy & 0xFFFF) << 16) | (cx & 0xFFFF)
        user32.SendMessageW(self.lv, LVM_SETITEMPOSITION, index, lparam)

    # ---------- 批量 ----------
    def snapshot(self) -> list[dict]:
        """读取所有图标：序号、名称、原始坐标、尺寸。"""
        out = []
        n = self.count()
        for i in range(n):
            x, y = self.pos_of(i)
            try:
                nm = self.name_of(i)
            except Exception:
                nm = ""
            out.append({"i": i, "name": nm, "x": x, "y": y})
        return out

    def restore(self, snap: list[dict]) -> None:
        for it in snap:
            self.set_pos(it["i"], it["x"], it["y"])

    def close(self) -> None:
        try:
            if self._buf:
                kernel32.VirtualFreeEx(self.hproc, ctypes.c_void_p(self._buf), 0, MEM_RELEASE)
            if self.hproc:
                kernel32.CloseHandle(self.hproc)
        except Exception:
            pass


# ---------------- 备份文件 ----------------
def backup_path(base_dir: str) -> str:
    return os.path.join(base_dir, ".icon_positions.json")


def save_backup(base_dir: str, snap: list[dict], screen: tuple[int, int]) -> str:
    p = backup_path(base_dir)
    data = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "screen": list(screen),
        "clean_exit": False,
        "items": snap,
    }
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return p


def load_backup(base_dir: str) -> dict | None:
    p = backup_path(base_dir)
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def mark_clean(base_dir: str) -> None:
    p = backup_path(base_dir)
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        d["clean_exit"] = True
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def clear_backup(base_dir: str) -> None:
    try:
        os.remove(backup_path(base_dir))
    except Exception:
        pass