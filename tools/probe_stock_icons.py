"""探测 SHGetStockIconInfo 的索引表，用于给“回收站/此电脑/控制面板”这类命名空间项取图标。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw  # noqa: E402
from app.icon_assets import hicon_to_image  # noqa: E402

shell32 = ctypes.WinDLL("shell32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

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


def get(siid: int) -> Image.Image | None:
    sii = SHSTOCKICONINFO()
    sii.cbSize = ctypes.sizeof(SHSTOCKICONINFO)
    hr = shell32.SHGetStockIconInfo(siid, SHGSI_ICON | SHGSI_LARGEICON, ctypes.byref(sii))
    if hr != 0 or not sii.hIcon:
        return None
    try:
        return hicon_to_image(sii.hIcon, 64)
    finally:
        user32.DestroyIcon(sii.hIcon)


def main() -> None:
    cell, cols = 76, 12
    imgs = []
    for i in range(0, 180):
        im = get(i)
        if im is None:
            continue
        imgs.append((i, im))
    rows = (len(imgs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), (24, 28, 34))
    d = ImageDraw.Draw(sheet)
    for k, (i, im) in enumerate(imgs):
        x = (k % cols) * cell
        y = (k // cols) * cell
        sheet.paste(im, (x + 6, y + 2), im)
        d.text((x + 4, y + 58), str(i), fill=(180, 220, 240))
    sheet.save(os.path.join(ROOT, ".stock.png"))
    print("saved .stock.png", sheet.size, "count", len(imgs))


if __name__ == "__main__":
    main()