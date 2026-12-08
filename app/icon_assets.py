"""
icon_assets.py — 抓取桌面上每个图标的真实位图（只读，不改动桌面状态）。

流程：
  1. 列出用户桌面与公共桌面目录里的文件/文件夹，建立「显示名 -> 路径」映射
  2. SHGetFileInfoW(SHGFI_SYSICONINDEX) 拿到系统图标索引
  3. shell32!SHGetImageList(SHIL_JUMBO) + IImageList::GetIcon 取 256px HICON
  4. DrawIconEx 画进 32 位 DIB -> PIL RGBA -> 高质量缩放
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

from PIL import Image, ImageDraw

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SHIL_LARGE = 0
SHIL_SMALL = 1
SHIL_EXTRALARGE = 2
SHIL_JUMBO = 4
ILD_TRANSPARENT = 0x0001
DI_NORMAL = 0x0003
BI_RGB = 0
DIB_RGB_COLORS = 0

SHGFI_ICON = 0x000000100
SHGFI_LARGEICON = 0x000000000
SHGFI_SYSICONINDEX = 0x00004000
CSIDL_DESKTOPDIRECTORY = 0x0010
CSIDL_COMMON_DESKTOPDIRECTORY = 0x0019

# 常见命名空间项目 -> Shell 解析名
NAMESPACE = {
    "此电脑": "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}",
    "This PC": "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}",
    "回收站": "::{645FF040-5081-101B-9F08-00AA002F954E}",
    "Recycle Bin": "::{645FF040-5081-101B-9F08-00AA002F954E}",
    "网络": "::{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}",
    "Network": "::{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}",
    "控制面板": "::{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}",
    "Control Panel": "::{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}",
    "用户": "::{59031A47-3F72-44A7-89C5-5595FE6B30EE}",
}

# ---- API 原型 ----
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.DestroyIcon.argtypes = [wt.HICON]
user32.DestroyIcon.restype = wt.BOOL
user32.DrawIconEx.argtypes = [
    wt.HDC, ctypes.c_int, ctypes.c_int, wt.HICON, ctypes.c_int, ctypes.c_int,
    wt.UINT, wt.HANDLE, wt.UINT,
]
user32.DrawIconEx.restype = wt.BOOL
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.DeleteDC.restype = wt.BOOL
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteObject.restype = wt.BOOL
gdi32.CreateDIBSection.argtypes = [
    wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD
]
gdi32.CreateDIBSection.restype = wt.HBITMAP
shell32.SHGetFileInfoW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p, wt.UINT, wt.UINT]
shell32.SHGetFileInfoW.restype = ctypes.c_size_t
shell32.SHGetFolderPathW.argtypes = [wt.HWND, ctypes.c_int, wt.HANDLE, wt.DWORD, wt.LPWSTR]
shell32.SHGetFolderPathW.restype = ctypes.c_long

SHGSI_ICON = 0x000000100
SHGSI_LARGEICON = 0x0


class SHSTOCKICONINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hIcon", wt.HICON),
        ("iSysImageIndex", ctypes.c_int),
        ("iIcon", ctypes.c_int),
        ("szPath", wt.WCHAR * 260),
    ]


shell32.SHGetStockIconInfo.argtypes = [ctypes.c_int, wt.UINT, ctypes.POINTER(SHSTOCKICONINFO)]
shell32.SHGetStockIconInfo.restype = ctypes.c_long

# 命名空间项目（此电脑/回收站/网络/控制面板）没法用 SHGetFileInfo 按路径取，
# 用系统自带 stock 图标补齐，索引取自 tools/probe_stock_icons.py 的对照表。
STOCK_ICONS = {
    "回收站": 31, "Recycle Bin": 31,
    "此电脑": 15, "This PC": 15,
    "网络": 17, "Network": 17,
    "控制面板": 35, "Control Panel": 35,
    "用户": 96,
}


def _stock_icon(siid: int, size: int = 256) -> Image.Image | None:
    sii = SHSTOCKICONINFO()
    sii.cbSize = ctypes.sizeof(SHSTOCKICONINFO)
    if shell32.SHGetStockIconInfo(siid, SHGSI_ICON | SHGSI_LARGEICON, ctypes.byref(sii)) != 0:
        return None
    if not sii.hIcon:
        return None
    try:
        return hicon_to_image(sii.hIcon, size)
    finally:
        user32.DestroyIcon(sii.hIcon)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def __init__(self, s: str = ""):
        super().__init__()
        if not s:
            return
        parts = s.strip("{}").split("-")
        self.Data1 = int(parts[0], 16)
        self.Data2 = int(parts[1], 16)
        self.Data3 = int(parts[2], 16)
        tail = parts[3] + parts[4]
        for i in range(8):
            self.Data4[i] = int(tail[2 * i : 2 * i + 2], 16)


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


class SHFILEINFO(ctypes.Structure):
    _fields_ = [
        ("hIcon", wt.HANDLE),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wt.DWORD),
        ("szDisplayName", wt.WCHAR * 260),
        ("szTypeName", wt.WCHAR * 80),
    ]


def _vtable_call(ptr: int, index: int, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])


_shell32_SHGetImageList = shell32.SHGetImageList
_shell32_SHGetImageList.argtypes = [
    ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)
]
_shell32_SHGetImageList.restype = ctypes.c_long


def _imagelist(which: int) -> int | None:
    iid = GUID("46EB5926-582E-4017-9FDF-E8998DAA0950")  # IID_IImageList
    p = ctypes.c_void_p()
    hr = _shell32_SHGetImageList(which, ctypes.byref(iid), ctypes.byref(p))
    if hr != 0 or not p.value:
        return None
    return p.value


def _imagelist_icon(piml: int, index: int) -> int:
    """IImageList::GetIcon (vtable 10)"""
    fn = _vtable_call(
        piml, 10, ctypes.c_long, ctypes.c_int, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)
    )
    h = ctypes.c_void_p()
    fn(piml, index, ILD_TRANSPARENT, ctypes.byref(h))
    return h.value or 0


def hicon_to_image(hicon: int, size: int = 256) -> Image.Image:
    hdc_screen = user32.GetDC(None)
    hdc = gdi32.CreateCompatibleDC(hdc_screen)

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = size
    bmi.bmiHeader.biHeight = -size
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB

    bits = ctypes.c_void_p()
    hbmp = gdi32.CreateDIBSection(
        hdc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0
    )
    old = gdi32.SelectObject(hdc, hbmp)
    ctypes.memset(bits.value, 0, size * size * 4)
    user32.DrawIconEx(hdc, 0, 0, hicon, size, size, 0, None, DI_NORMAL)

    buf = ctypes.string_at(bits.value, size * size * 4)
    img = Image.frombuffer("RGBA", (size, size), buf, "raw", "BGRA", 0, 1).copy()
    if img.getchannel("A").getextrema()[1] == 0:
        img.putalpha(255)

    gdi32.SelectObject(hdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc)
    user32.ReleaseDC(None, hdc_screen)
    return img


def desktop_icon_size(default: int = 48) -> int:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Bags\1\Desktop"
        ) as k:
            v, _ = winreg.QueryValueEx(k, "IconSize")
            return int(v)
    except Exception:
        return default


def _desktop_dirs() -> list[str]:
    out = []
    for csidl in (CSIDL_DESKTOPDIRECTORY, CSIDL_COMMON_DESKTOPDIRECTORY):
        buf = ctypes.create_unicode_buffer(520)
        if shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
            out.append(buf.value)
    return out


def _name_to_path() -> dict[str, str]:
    m: dict[str, str] = {}
    for base in _desktop_dirs():
        try:
            for nm in os.listdir(base):
                p = os.path.join(base, nm)
                stem, ext = os.path.splitext(nm)
                m.setdefault(stem, p)
                m.setdefault(nm, p)
                if ext.lower() in (".lnk", ".url"):
                    m.setdefault(stem, p)
        except Exception:
            continue
    for k, v in NAMESPACE.items():
        m.setdefault(k, v)
    return m


def _sysicon_index(path: str) -> int | None:
    sfi = SHFILEINFO()
    r = shell32.SHGetFileInfoW(
        path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_SYSICONINDEX | SHGFI_LARGEICON
    )
    if not r:
        return None
    return sfi.iIcon


def _fallback_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    m = max(2, size // 8)
    dr.rounded_rectangle(
        [m, m, size - m, size - m], radius=size // 6,
        outline=(120, 235, 255, 255), width=max(2, size // 16),
    )
    return img


_OPEN_MAP: dict[str, str] | None = None


def open_item(name: str) -> bool:
    """按桌面显示名打开对应程序/文件夹（点击精灵时用）。"""
    global _OPEN_MAP
    if _OPEN_MAP is None:
        _OPEN_MAP = _name_to_path()
    p = _OPEN_MAP.get(name)
    if not p:
        return False
    try:
        os.startfile(p)  # noqa: S606 - 打开用户桌面上的对象
        return True
    except Exception:
        return False


def load_desktop_icons(names: list[str], size: int = 128) -> list[dict]:
    """按显示名取图标：返回 [{name, img}]，顺序与传入一致。"""
    paths = _name_to_path()
    jumbo = _imagelist(SHIL_JUMBO) or _imagelist(SHIL_EXTRALARGE)
    out = []
    cache: dict[str, Image.Image] = {}
    for nm in names:
        img = cache.get(nm)
        if img is None:
            p = paths.get(nm)
            idx = _sysicon_index(p) if p else None
            if idx is not None and jumbo:
                h = _imagelist_icon(jumbo, idx)
                if h:
                    try:
                        img = hicon_to_image(h, 256)
                    finally:
                        user32.DestroyIcon(h)
            if img is None or img.getbbox() is None:
                siid = STOCK_ICONS.get(nm)
                if siid is not None:
                    img = _stock_icon(siid, 256)
            if img is None or img.getbbox() is None:
                img = _fallback_icon(256)
            if img.size[0] != size:
                img = img.resize((size, size), Image.LANCZOS)
            cache[nm] = img
        out.append({"name": nm, "img": img})
    return out