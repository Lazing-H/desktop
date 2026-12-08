"""config.py — 视觉与手感参数。"""

# ---------- 品牌 ----------
APP_NAME = "图标风暴"
APP_NAME_EN = "ICONSTORM"
VERSION = "1.0"

# ---------- 配色（青蓝 / 品红 / 紫罗兰）----------
CYAN = (62, 240, 255)
CYAN_DIM = (30, 140, 170)
MAGENTA = (255, 72, 214)
VIOLET = (140, 110, 255)
WHITE = (240, 252, 255)
DEEP = (8, 14, 26)

# ---------- 物理 ----------
SPRING_K = 52.0        # 弹簧刚度
SPRING_DAMP = 10.2     # 阻尼
PET_RADIUS = 430       # 桌宠引力半径
PET_RING = 132         # 环绕半径
PET_PULL = 0.88        # 吸附强度

# ---------- 桌宠 ----------
PET_SIZE = 112
PET_LAG = 0.22         # 跟随延迟（0~1，越小越跟手）
PET_TRAIL = 26

# ---------- 特效 ----------
MAX_SPARKS = 460
BURST_RADIUS = 470
VORTEX_RADIUS = 96

# ---------- 图标 ----------
SPRITE_BASE = 128      # 图标精灵内部基准边长（px）
ICON_OFFSET_X = 38     # 单元格左边缘 -> 图标中心
ICON_OFFSET_Y = 25     # 单元格上边缘 -> 图标中心

# ---------- 帧率 ----------
TARGET_FPS = 60
MAX_DT = 1 / 30

# ---------- 窗口层级 ----------
# False: 只盖在墙纸之上、普通窗口之下（不挡正在用的程序）
# True : 永远置顶（特效始终可见，但会盖住所有窗口）
OVERLAY_TOPMOST = False

# ---------- 交互 ----------
CLICK_TO_OPEN = True   # 单击被控图标 -> 打开对应程序/文件夹
QUICK_CLICK_MS = 420
CLICK_SLOP = 6