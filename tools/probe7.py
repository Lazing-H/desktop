"""探针7：按桌面文件名 -> SHGetFileInfo 系统图标索引 -> JUMBO(256px) 图标。"""
import sys, os, ctypes
import ctypes.wintypes as wt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.desktop_icons import DesktopIcons
from app import icon_assets as ia
from PIL import Image, ImageDraw

shell32 = ia.shell32
shell32.SHGetFileInfoW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p, wt.UINT, wt.UINT]
shell32.SHGetFileInfoW.restype = ctypes.c_size_t
shell32.SHGetFolderPathW.argtypes = [wt.HWND, ctypes.c_int, wt.HANDLE, wt.DWORD, wt.LPWSTR]
shell32.SHGetFolderPathW.restype = ctypes.c_long

SHGFI_SYSICONINDEX = 0x4000
SHGFI_LARGEICON = 0x0000
CSIDL_DESKTOPDIRECTORY = 0x0010
CSIDL_COMMON_DESKTOPDIRECTORY = 0x0019


class SHFILEINFO(ctypes.Structure):
    _fields_ = [
        ("hIcon", wt.HANDLE),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wt.DWORD),
        ("szDisplayName", wt.WCHAR * 260),
        ("szTypeName", wt.WCHAR * 80),
    ]


def sysicon_index(path):
    sfi = SHFILEINFO()
    r = shell32.SHGetFileInfoW(path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_SYSICONINDEX | SHGFI_LARGEICON)
    if not r:
        return None
    return sfi.iIcon


def deskdirs():
    out = []
    for csidl in (CSIDL_DESKTOPDIRECTORY, CSIDL_COMMON_DESKTOPDIRECTORY):
        buf = ctypes.create_unicode_buffer(520)
        if shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
            out.append(buf.value)
    return out


dr = deskdirs()
print("desktop dirs:", dr)
paths = {}
for base in dr:
    try:
        for nm in os.listdir(base):
            p = os.path.join(base, nm)
            stem = os.path.splitext(nm)[0]
            paths.setdefault(stem, p)
    except Exception as e:
        print("skip", base, e)
print("files:", len(paths))

d = DesktopIcons()
names = [d.name_of(i) for i in range(d.count())]
jumbo = ia._imagelist(ia.SHIL_JUMBO)
large = ia._imagelist(ia.SHIL_EXTRALARGE)
print("jumbo list:", jumbo, "exlarge:", large)

tiles = []
miss = []
for i, nm in enumerate(names):
    p = paths.get(nm)
    if not p:
        miss.append(nm)
        idx = None
    else:
        idx = sysicon_index(p)
    img = None
    if idx is not None:
        for lst in (jumbo, large):
            if not lst:
                continue
            h = ia._imagelist_icon(lst, idx)
            if h:
                img = ia.hicon_to_image(h, 96)
                ia.user32.DestroyIcon(h)
                if img.getbbox():
                    break
                img = None
    if img is None:
        img = ia._fallback_icon(96)
    tiles.append((nm, img))
print("missed names:", miss)

cols = 6
cell = 110
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cell, rows * (cell + 16)), (16, 18, 24))
drw = ImageDraw.Draw(sheet)
for k, (nm, im) in enumerate(tiles):
    x = (k % cols) * cell
    y = (k // cols) * (cell + 16)
    sheet.paste(im, (x + 7, y + 4), im)
    drw.text((x + 4, y + cell - 6), (nm[:9] if nm else "?"), fill=(120, 220, 255))
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp_icons2.png")
sheet.save(out)
print("saved", out)
d.close()