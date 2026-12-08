"""
overlay.py — 全屏透明点击穿透的叠加窗口 (UpdateLayeredWindow)。

用一块 32 位 DIB 作为画布，每帧把 PIL 图像塞进去刷新。
窗口带 WS_EX_TRANSPARENT，鼠标穿透，不影响桌面操作。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000
SW_SHOWNOACTIVATE = 4
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79
DI_NORMAL = 0x0003
BI_RGB = 0
DIB_RGB_COLORS = 0


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long), ("top", ctypes.c_long),
        ("right", ctypes.c_long), ("bottom", ctypes.c_long),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT),
        ("style", wt.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
        ("hIconSm", wt.HICON),
    ]


user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.SystemParametersInfoW.restype = wt.BOOL
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wt.HWND
user32.UpdateLayeredWindow.argtypes = [
    wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC,
    ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(BLENDFUNCTION), wt.DWORD,
]
user32.UpdateLayeredWindow.restype = wt.BOOL
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateDIBSection.argtypes = [
    wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD
]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT
]

_VIRTUAL = (0, 0)
_SIZE = (0, 0)


def virtual_screen() -> tuple[int, int, int, int]:
    """(x, y, w, h) 覆盖所有显示器的物理像素矩形。"""
    return (
        user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    )


SPI_GETWORKAREA = 0x0030


def work_area() -> tuple[int, int, int, int]:
    """主显示器工作区（避开任务栏）：(left, top, right, bottom)。"""
    r = RECT()
    try:
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


_wndproc_ref = None


def _wndproc(hwnd, msg, wparam, lparam):
    if msg == 0x0084:  # WM_NCHITTEST
        return -1  # HTTRANSPARENT
    if msg == 0x0014:  # WM_ERASEBKGND
        return 1
    if msg == 0x0002:  # WM_DESTROY
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t


class Overlay:
    """全屏透明画布。"""

    def __init__(self, title: str = "IconStorm Overlay", topmost: bool = False) -> None:
        global _wndproc_ref
        self.topmost = topmost
        self.x, self.y, self.w, self.h = virtual_screen()
        hinst = kernel32.GetModuleHandleW(None)
        self._cls = "IconStormOverlayWnd"

        _wndproc_ref = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
        )(_wndproc)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = ctypes.cast(_wndproc_ref, ctypes.c_void_p)
        wc.hInstance = hinst
        wc.hCursor = None
        wc.hbrBackground = None
        wc.lpszClassName = self._cls
        user32.RegisterClassExW(ctypes.byref(wc))

        ex = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if topmost:
            ex |= WS_EX_TOPMOST
        self.hwnd = user32.CreateWindowExW(
            ex, self._cls, title, WS_POPUP,
            self.x, self.y, self.w, self.h, None, None, hinst, None,
        )
        if not self.hwnd:
            raise RuntimeError("创建叠加窗口失败")

        self.hdc_screen = user32.GetDC(None)
        self.hdc_mem = gdi32.CreateCompatibleDC(self.hdc_screen)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.w
        bmi.bmiHeader.biHeight = -self.h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self._bits = ctypes.c_void_p()
        self.hbmp = gdi32.CreateDIBSection(
            self.hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(self._bits), None, 0
        )
        gdi32.SelectObject(self.hdc_mem, self.hbmp)

        self._blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        self._pt_src = wt.POINT(0, 0)
        self._pt_dst = wt.POINT(self.x, self.y)
        self._size = wt.SIZE(self.w, self.h)

        self.canvas = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.blit(self.canvas)

    # ---------------- 绘制接口 ----------------
    @property
    def size(self) -> tuple[int, int]:
        return self.w, self.h

    def to_local(self, sx: int, sy: int) -> tuple[int, int]:
        return sx - self.x, sy - self.y

    def commit(self) -> None:
        """把 canvas 推到屏幕。"""
        data = self.canvas.tobytes("raw", "BGRA")
        ctypes.memmove(self._bits.value, data, len(data))
        user32.UpdateLayeredWindow(
            self.hwnd, self.hdc_screen, ctypes.byref(self._pt_dst), ctypes.byref(self._size),
            self.hdc_mem, ctypes.byref(self._pt_src), 0, ctypes.byref(self._blend), ULW_ALPHA,
        )

    def blit(self, img: Image.Image) -> None:
        self.canvas.paste(img, (0, 0))
        self.commit()

    def raise_top(self) -> None:
        user32.SetWindowPos(self.hwnd, wt.HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def clear(self) -> None:
        self.canvas.paste((0, 0, 0, 0), (0, 0, self.w, self.h))

    def close(self) -> None:
        try:
            user32.DestroyWindow(self.hwnd)
        except Exception:
            pass
        try:
            gdi32.DeleteObject(self.hbmp)
            gdi32.DeleteDC(self.hdc_mem)
            user32.ReleaseDC(None, self.hdc_screen)
        except Exception:
            pass