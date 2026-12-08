"""
scene.py — 图标风暴的核心：图标物理、桌面宠物、粒子与 HUD 绘制。

坐标全部使用屏幕物理像素；绘制时通过 overlay.to_local 转换到画布局部坐标。
"""
from __future__ import annotations

import math
import random
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import config as C

# ---------------------------------------------------------------- 字体
_FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\msyhbd.ttc", 0),
    (r"C:\Windows\Fonts\msyh.ttc", 0),
    (r"C:\Windows\Fonts\simhei.ttf", 0),
]
_MONO_CANDIDATES = [
    (r"C:\Windows\Fonts\consola.ttf", 0),
    (r"C:\Windows\Fonts\msyh.ttc", 0),
]
_font_cache: dict = {}


def get_font(size: int, mono: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, mono)
    if key in _font_cache:
        return _font_cache[key]
    cands = _MONO_CANDIDATES if mono else _FONT_CANDIDATES
    for path, idx in cands + _FONT_CANDIDATES:
        try:
            f = ImageFont.truetype(path, size, index=idx)
            _font_cache[key] = f
            return f
        except Exception:
            continue
    f = ImageFont.load_default()
    _font_cache[key] = f
    return f


# ---------------------------------------------------------------- 精灵工具
def make_radial(size: int, color, inner_alpha=255, power=2.2) -> Image.Image:
    """径向渐变光晕。"""
    img = Image.new("L", (size, size), 0)
    px = img.load()
    c = size / 2.0
    for y in range(size):
        dy = y - c
        for x in range(size):
            d = math.hypot(x - c, dy) / c
            if d >= 1:
                continue
            v = int(inner_alpha * (1 - d) ** power)
            px[x, y] = max(0, min(255, v))
    out = Image.new("RGBA", (size, size), color + (0,))
    out.putalpha(img)
    return out


def make_ring(size: int, color, width: int, blur: int = 5, alpha: int = 255) -> Image.Image:
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    m = width + blur + 2
    r = size // 2 - m
    d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r],
              outline=color + (alpha,), width=width)
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(g, layer)


def make_text(text: str, size: int, color, mono=False, weight=1, shadow=True) -> Image.Image:
    f = get_font(size, mono)
    tmp = Image.new("RGBA", (1, 1))
    d = ImageDraw.Draw(tmp)
    box = d.textbbox((0, 0), text, font=f)
    w = max(1, box[2] - box[0] + 8 * weight)
    h = max(1, box[3] - box[1] + 8 * weight)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox, oy = 4 * weight, 4 * weight
    if shadow:
        for dx, dy in ((1, 1), (0, 1), (1, 0)):
            d.text((ox + dx, oy + dy - box[1]), text, font=f, fill=(0, 0, 0, 170))
    d.text((ox, oy - box[1]), text, font=f, fill=color)
    return img


def make_label(text: str, size: int = 12, color=(208, 244, 255, 235),
               max_w: int = 74, shadow: bool = True) -> Image.Image:
    """桌面图标名字：按像素宽度裁到单元格内（超长补省略号），避免压到隔壁图标。"""
    f = get_font(size)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    s = text
    if probe.textlength(s, font=f) > max_w:
        while s and probe.textlength(s + "…", font=f) > max_w:
            s = s[:-1]
        s = s + "…"
    return make_text(s, size, color, shadow=shadow)


def icon_glow(base: Image.Image, color, blur=17, gain=1.0, cap=92) -> Image.Image:
    """只保留图标轮廓外侧的柔光（内部被原图覆盖），避免整块发光。"""
    alpha = base.getchannel("A")
    halo = ImageChops.subtract(alpha.filter(ImageFilter.GaussianBlur(blur)), alpha)
    halo = halo.point(lambda v: min(cap, int(v * gain)))
    out = Image.new("RGBA", base.size, color + (0,))
    out.putalpha(halo)
    return out


# ---------------------------------------------------------------- 图标
class IconSprite:
    def __init__(self, idx: int, name: str, home: tuple[float, float], img: Image.Image,
                 icon_px: int = 48):
        self.i = idx
        self.name = name
        self.home = home
        self.x, self.y = home
        self.vx = self.vy = 0.0
        self.scale = 1.0
        self.t_scale = 1.0
        self.angle = 0.0
        self.t_angle = 0.0
        self.icon_px = icon_px
        self.base = img
        self.glow = icon_glow(img, C.CYAN, blur=10, gain=0.9)
        self.label = make_label(name, 12) if name else None
        self.energy = 0.0
        self.orbit_angle = random.uniform(0, math.tau)
        self.bx = self.by = 0.0
        self.spin = random.uniform(-1, 1)
        self._cache_key = None
        self._cache_img = None
        self._hist: list[tuple[float, float]] = []

    # 目标尺寸（px）
    @property
    def disp_size(self) -> int:
        return max(1, int(self.icon_px * self.scale))

    def set_home(self, cx: float, cy: float) -> None:
        self.home = (cx, cy)
        self.x, self.y = cx, cy

    def image(self) -> Image.Image:
        size = self.disp_size
        ab = int(round(self.angle / 4.0)) * 4 if abs(self.angle) > 1.5 else 0
        key = (size, ab)
        if key == self._cache_key and self._cache_img is not None:
            return self._cache_img
        img = self.base.resize((size, size), Image.BILINEAR)
        if ab:
            img = img.rotate(-ab, resample=Image.BILINEAR, expand=True)
        self._cache_key = key
        self._cache_img = img
        return img


# ---------------------------------------------------------------- 粒子
class Spark:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color", "drag", "grav")

    def __init__(self, x, y, vx, vy, life, size, color):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.size = size
        self.color = color
        self.drag = 1.6
        self.grav = 0.0


class Shockwave:
    __slots__ = ("x", "y", "r", "speed", "life", "max_life", "color", "width")

    def __init__(self, x, y, speed, life, color, width=3):
        self.x, self.y = x, y
        self.r = 6.0
        self.speed = speed
        self.life = self.max_life = life
        self.color = color
        self.width = width


# ---------------------------------------------------------------- 桌宠
class Pet:
    def __init__(self, x: float, y: float):
        self.x, self.y = x, y
        self.tx, self.ty = x, y
        self.vx = self.vy = 0.0
        self.phase = 0.0
        self.blink = 3.0
        self.eye = (0.0, 0.0)
        self.trail: list[tuple[float, float, float]] = []
        self.energy = 0.6
        self.pulse = 0.0

    def update(self, dt: float, cx: float, cy: float, look: tuple[float, float] | None):
        self.tx, self.ty = cx, cy
        k = 1.0 - (1.0 - C.PET_LAG) ** (dt * 60.0)
        px, py = self.x, self.y
        self.x += (self.tx - self.x) * k * 1.9
        self.y += (self.ty - self.y) * k * 1.9
        self.vx = (self.x - px) / max(dt, 1e-4)
        self.vy = (self.y - py) / max(dt, 1e-4)
        self.phase += dt * 2.1
        self.blink -= dt
        if self.blink < 0:
            self.blink = random.uniform(2.6, 6.0)
        self.pulse = max(0.0, self.pulse - dt * 2.4)
        if look:
            ex = max(-1.0, min(1.0, (look[0] - self.x) / 260.0))
            ey = max(-1.0, min(1.0, (look[1] - self.y) / 260.0))
            self.eye = (self.eye[0] + (ex - self.eye[0]) * 0.12,
                        self.eye[1] + (ey - self.eye[1]) * 0.12)
        self.trail.append((self.x, self.y, 1.0))
        if len(self.trail) > C.PET_TRAIL:
            self.trail.pop(0)
        for k2 in range(len(self.trail)):
            t = self.trail[k2]
            self.trail[k2] = (t[0], t[1], t[2] * 0.93)


# ---------------------------------------------------------------- 场景
class Scene:
    IDLE, VORTEX, BURST, PUSH = "idle", "vortex", "burst", "push"

    def __init__(self, overlay, items: list[dict], icon_px: int = 48):
        self.ov = overlay
        self.W, self.H = overlay.size
        self.icon_px = icon_px
        self.items = items
        self.sprites: list[IconSprite] = []
        for it in items:
            cx = it["x"] + C.ICON_OFFSET_X
            cy = it["y"] + C.ICON_OFFSET_Y
            self.sprites.append(IconSprite(it["i"], it.get("name", ""), (cx, cy), it["img"], icon_px))

        total = self.total = max(1, len(self.sprites))
        sx = sum(s.home[0] for s in self.sprites) / total
        sy = sum(s.home[1] for s in self.sprites) / total
        self.centroid = (sx, sy)

        self.pet = Pet(sx + 240, sy + 120)
        self.mode = self.IDLE
        self.mode_age = 0.0
        self.push_dir = (0.0, 0.0)
        self.push_amp = 0.0
        self.focus = self.centroid
        self.sparks: list[Spark] = []
        self.waves: list[Shockwave] = []
        self.t = 0.0
        self.fps = 60.0
        self.gesture_name = "鼠标"
        self._pet_cool = 0.0
        self._vortex_cool = 0.0
        self.exiting = False
        self.pet_lock: tuple[float, float] | None = None

        # 预渲染素材
        self.dot = {
            C.CYAN: make_radial(32, C.CYAN, 255, 2.0),
            C.MAGENTA: make_radial(32, C.MAGENTA, 255, 2.0),
            C.WHITE: make_radial(32, C.WHITE, 255, 1.8),
            C.VIOLET: make_radial(32, C.VIOLET, 255, 2.0),
        }
        self.ring = make_ring(256, C.CYAN, 6, blur=6, alpha=235)
        self.ring_m = make_ring(256, C.MAGENTA, 5, blur=7, alpha=220)
        self.aura = make_radial(320, C.CYAN, 200, 2.6)
        self.aura_w = make_radial(320, C.WHITE, 170, 2.2)
        self.orb = self._make_orb(256)
        self.vign = self._make_vignette(760)
        self._hud_static = None
        self._text_cache: dict = {}
        self.dirty = None

    # ---------------------------------------------------------- 素材
    @staticmethod
    def _make_vignette(size: int) -> Image.Image:
        img = Image.new("L", (size, size), 0)
        d = ImageDraw.Draw(img)
        steps = 52
        for i in range(steps, 0, -1):
            r = size / 2 * i / steps
            a = int(24 * (1 - i / steps) ** 1.5)
            d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=a)
        img = img.filter(ImageFilter.GaussianBlur(22))
        out = Image.new("RGBA", (size, size), (2, 6, 14, 0))
        out.putalpha(img)
        return out

    @staticmethod
    def _make_orb(size: int) -> Image.Image:
        """桌宠的深色球体：中间深、边缘透明，让霓虹边缘和眼睛更清楚。"""
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        px = img.load()
        c = size / 2.0
        for y in range(size):
            for x in range(size):
                d = math.hypot(x - c, y - c) / c
                if d >= 1.0:
                    continue
                a = int(232 * (1.0 - d ** 3.2))
                px[x, y] = (6, 18, 34, max(0, min(255, a)))
        return img.filter(ImageFilter.GaussianBlur(2))

    def text(self, s: str, size: int, color, mono=False) -> Image.Image:
        key = (s, size, color, mono)
        img = self._text_cache.get(key)
        if img is None:
            img = make_text(s, size, color, mono)
            if len(self._text_cache) > 220:
                self._text_cache.clear()
            self._text_cache[key] = img
        return img

    # ---------------------------------------------------------- 输入
    def set_gesture(self, kind: str, source: str = "手") -> None:
        self.gesture_name = source
        if kind == "fist":
            self.mode = self.VORTEX
            self.mode_age = 0.0
            self.focus = (self.pet.x, self.pet.y)
        elif kind == "open":
            if self.mode == self.VORTEX:
                self.focus = (self.pet.x, self.pet.y)
            self._burst()
        elif kind in ("left", "right", "up", "down"):
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[kind]
            self.push_dir = (dx, dy)
            self.push_amp = min(300.0, self.push_amp + 190.0)
            self.mode = self.PUSH
            self.mode_age = 0.0
        elif kind == "release":
            self.push_amp = 0.0
            if self.mode in (self.VORTEX, self.PUSH):
                self.mode = self.IDLE
                self.mode_age = 0.0

    def _burst(self) -> None:
        self.mode = self.BURST
        self.mode_age = 0.0
        fx, fy = self.focus
        rnd = random.uniform
        for s in self.sprites:
            a = math.atan2(s.y - fy, s.x - fx) + rnd(-0.30, 0.30)
            s.orbit_angle = a
            s.spin = rnd(0.7, 1.5) * (1 if rnd(0, 1) > 0.5 else -1)
            s.t_scale = rnd(1.05, 1.32)
        self.waves.append(Shockwave(fx, fy, 1500, 0.85, C.CYAN, 4))
        self.waves.append(Shockwave(fx, fy, 980, 1.05, C.MAGENTA, 2))
        for _ in range(70):
            a = rnd(0, math.tau)
            sp = rnd(320, 1350)
            col = C.CYAN if rnd(0, 1) > 0.45 else (C.MAGENTA if rnd(0, 1) > 0.5 else C.WHITE)
            self.sparks.append(Spark(fx, fy, math.cos(a) * sp, math.sin(a) * sp,
                                     rnd(0.45, 1.1), rnd(5, 15), col))
        self.pet.pulse = 1.0

    def pulse(self, x: float, y: float) -> None:
        """点击/轻触：一圈脉冲 + 冲击波。"""
        self.waves.append(Shockwave(x, y, 1150, 0.62, C.CYAN, 3))
        for _ in range(26):
            a = random.uniform(0, math.tau)
            sp = random.uniform(220, 780)
            self.sparks.append(Spark(x, y, math.cos(a) * sp, math.sin(a) * sp,
                                     random.uniform(0.3, 0.7), random.uniform(4, 11), C.CYAN))
        self.pet.pulse = 1.0

    # ---------------------------------------------------------- 更新
    def update(self, dt: float, cursor: tuple[float, float], fps: float) -> None:
        self.t += dt
        self.fps = fps
        self.mode_age += dt
        pet = self.pet

        # 找最近图标作为宠物视线目标
        near = min(self.sprites, key=lambda s: (s.x - cursor[0]) ** 2 + (s.y - cursor[1]) ** 2,
                   default=None)
        if self.pet_lock:
            pet.update(dt, self.pet_lock[0], self.pet_lock[1], (near.x, near.y) if near else None)
        else:
            pet.update(dt, cursor[0], cursor[1], (near.x, near.y) if near else None)

        # 模式收尾
        if self.mode == self.BURST and self.mode_age > 0.55:
            self.mode = self.IDLE
            self.mode_age = 0.0
        if self.mode == self.PUSH:
            self.push_amp *= (1 - min(0.9, dt * 2.6))
            if self.push_amp < 6:
                self.mode = self.IDLE
        if self.mode == self.VORTEX:
            self.focus = (pet.x, pet.y)

        # 宠物拖尾火花
        self._pet_cool -= dt
        if self._pet_cool <= 0 and (abs(pet.vx) + abs(pet.vy)) > 260:
            self._pet_cool = 0.016
            self.sparks.append(Spark(pet.x + random.uniform(-12, 12),
                                     pet.y + random.uniform(-12, 12),
                                     -pet.vx * 0.10 + random.uniform(-40, 40),
                                     -pet.vy * 0.10 + random.uniform(-40, 40),
                                     random.uniform(0.25, 0.55), random.uniform(3, 9), C.CYAN))

        # 奇点：向内流动的流光
        if self.mode == self.VORTEX:
            self._vortex_cool -= dt
            if self._vortex_cool <= 0:
                self._vortex_cool = 0.018
                fx, fy = self.focus
                for _ in range(3):
                    a = random.uniform(0, math.tau)
                    r0 = random.uniform(240, 400)
                    sx = fx + math.cos(a) * r0
                    sy = fy + math.sin(a) * r0 * 0.84
                    sp = random.uniform(420, 780)
                    p = Spark(sx, sy, -math.cos(a) * sp - math.sin(a) * 60,
                              -math.sin(a) * sp + math.cos(a) * 60,
                              random.uniform(0.32, 0.6), random.uniform(5, 12),
                              C.CYAN if random.random() > 0.3 else C.MAGENTA)
                    p.drag = 0.2
                    self.sparks.append(p)

        self._update_icons(dt)
        self._update_particles(dt)

    def _update_icons(self, dt: float) -> None:
        mode = self.mode
        t = self.t
        pet = self.pet
        R = C.PET_RADIUS
        for s in self.sprites:
            hx, hy = s.home
            tx, ty = hx, hy
            ts = 1.0
            tang = 0.0

            if self.exiting:
                k = C.SPRING_K * 1.4
                ax = (hx - s.x) * k - s.vx * C.SPRING_DAMP
                ay = (hy - s.y) * k - s.vy * C.SPRING_DAMP
                s.vx += ax * dt
                s.vy += ay * dt
                s.x += s.vx * dt
                s.y += s.vy * dt
                s.scale += (1.0 - s.scale) * min(1.0, dt * 10.0)
                s.angle += (0.0 - s.angle) * min(1.0, dt * 10.0)
                continue

            if mode == self.VORTEX:
                fx, fy = self.focus
                ring = s.i % 3
                slot = (s.i // 3) % 10          # 每条环 10 格，均匀分布
                growth = min(1.0, 0.30 + self.mode_age * 1.6)
                base_r = (132.0, 214.0, 300.0)[ring] * growth
                spin = self.t * (1.15 if ring != 1 else -0.95)
                ang = slot * math.tau / 10 + spin + ring * 0.14
                s.orbit_angle = ang
                r = base_r * (0.94 + 0.06 * math.sin(self.t * 2 + s.i * 0.7))
                tx = fx + math.cos(ang) * r
                ty = fy + math.sin(ang) * r * 0.86
                ts = 0.95 + 0.05 * ring
                tang = math.degrees(ang) + 90
            elif mode == self.BURST:
                fx, fy = self.focus
                k = min(1.0, self.mode_age / 0.18)
                rr = C.BURST_RADIUS * (0.5 + 0.5 * k) * (0.78 + 0.62 * ((s.i % 5) / 4.0))
                tx = fx + math.cos(s.orbit_angle) * rr
                ty = fy + math.sin(s.orbit_angle) * rr * 0.92
                ts = 1.18
                tang = math.degrees(s.orbit_angle) + 90
            elif mode == self.PUSH:
                dx, dy = self.push_dir
                # 相位按屏幕位置给，整片图标像波浪一样一起推，不会互相穿越叠成一坨
                wave = 1.0 + 0.20 * math.sin(t * 4.2 - (hx * 0.006 + hy * 0.005))
                tx = hx + dx * self.push_amp * wave
                ty = hy + dy * self.push_amp * wave
                tang = dx * 6.0 + dy * 4.0
            # 屏内约束
            m = 28
            tx = max(m, min(self.W - m, tx))
            ty = max(m, min(self.H - m, ty))

            # 桌宠引力场（VORTEX 时减弱）
            dpx = s.x - pet.x
            dpy = s.y - pet.y
            dist = math.hypot(dpx, dpy) + 1e-6
            if dist < R:
                w = (1 - dist / R) ** 1.45 * C.PET_PULL
                if mode == self.VORTEX:
                    w *= 0.10
                ang = math.atan2(dpy, dpx) + dt * (1.5 + 0.6 * s.spin)
                ring_r = C.PET_RING * (0.72 + 0.42 * ((s.i % 3) / 2.0))
                ox = pet.x + math.cos(ang) * ring_r
                oy = pet.y + math.sin(ang) * ring_r * 0.92
                tx = tx * (1 - w) + ox * w
                ty = ty * (1 - w) + oy * w
                ts = ts * (1 - w * 0.35) + (0.92 + 0.18 * math.sin(t * 6 + s.i)) * w * 0.35
                tang = tang * (1 - w) + (math.degrees(ang) + 90) * w

            # 弹簧积分
            k = C.SPRING_K
            damp = C.SPRING_DAMP
            ax = (tx - s.x) * k - s.vx * damp
            ay = (ty - s.y) * k - s.vy * damp
            s.vx += ax * dt
            s.vy += ay * dt
            s.x += s.vx * dt
            s.y += s.vy * dt

            # 缩放 / 旋转（图标只做≤20°的倾斜，保持可辨识度）
            s.t_scale = ts
            s.scale += (s.t_scale - s.scale) * min(1.0, dt * 9.0)
            tilt = max(-20.0, min(20.0, -s.vx * 0.018))
            s.angle += (tilt - s.angle) * min(1.0, dt * 9.0)

            spd = math.hypot(s.vx, s.vy)
            s.energy = min(1.0, spd / 900.0)
            if spd > 760:
                s._hist.append((s.x, s.y))
                if len(s._hist) > 4:
                    s._hist.pop(0)
            elif s._hist:
                s._hist.pop(0)

    def _update_particles(self, dt: float) -> None:
        keep = []
        for p in self.sparks:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vx -= p.vx * p.drag * dt
            p.vy -= p.vy * p.drag * dt + p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            keep.append(p)
        self.sparks = keep[-C.MAX_SPARKS:]

        for w in self.waves:
            w.life -= dt
            w.r += w.speed * dt
            w.speed *= (1 - 1.1 * dt)
        self.waves = [w for w in self.waves if w.life > 0]

    # ---------------------------------------------------------- 绘制
    def draw(self) -> None:
        canvas = self.ov.canvas
        if self.dirty:
            canvas.paste((0, 0, 0, 0), self.dirty)
        box = [0, 0, 0, 0]
        ok = [False]

        def track(x, y, w, h):
            x0, y0 = int(x), int(y)
            x1, y1 = int(x + w), int(y + h)
            if not ok[0]:
                box[0], box[1], box[2], box[3] = x0, y0, x1, y1
                ok[0] = True
            else:
                box[0] = min(box[0], x0)
                box[1] = min(box[1], y0)
                box[2] = max(box[2], x1)
                box[3] = max(box[3], y1)

        def paste(img, x, y):
            x, y = int(x), int(y)
            canvas.paste(img, (x, y), img)
            track(x, y, img.width, img.height)

        # 引力场暗角（让霓虹更亮）
        vig = self.vign
        vs = 1180
        vimg = vig.resize((vs, vs), Image.BILINEAR) if vs != vig.width else vig
        paste(vimg, self.pet.x - vs / 2, self.pet.y - vs / 2)

        # 图标与宠物之间的能量丝
        d = ImageDraw.Draw(canvas)
        near, nd = None, 1e9
        for s in self.sprites:
            dd = math.hypot(s.x - self.pet.x, s.y - self.pet.y)
            if dd < nd:
                near, nd = s, dd
        for s in self.sprites:
            dist = math.hypot(s.x - self.pet.x, s.y - self.pet.y)
            if dist < C.PET_RADIUS * 0.62:
                a = int(95 * (1 - dist / (C.PET_RADIUS * 0.62)))
                if a <= 4:
                    continue
                mx = (s.x + self.pet.x) / 2 + math.sin(self.t * 3 + s.i) * 26
                my = (s.y + self.pet.y) / 2 + math.cos(self.t * 3.4 + s.i) * 26
                d.line([(self.pet.x, self.pet.y), (mx, my)], fill=C.CYAN + (a,), width=1)
                d.line([(mx, my), (s.x, s.y)], fill=C.CYAN + (max(0, a - 30),), width=1)
                track(min(s.x, self.pet.x) - 40, min(s.y, self.pet.y) - 40,
                      abs(s.x - self.pet.x) + 80, abs(s.y - self.pet.y) + 80)

        # 奇点：旋转的吸积环
        if self.mode == self.VORTEX:
            fx, fy = self.focus
            for k, rr in enumerate((166.0, 248.0, 334.0)):
                ang0 = self.t * (52 if k % 2 == 0 else -38) + k * 40
                segs = 16 - k * 2
                step = 360.0 / segs
                for seg in range(segs):
                    if (seg + k) % 3 == 0:
                        continue
                    a1 = ang0 + seg * step
                    d.arc([fx - rr, fy - rr * 0.84, fx + rr, fy + rr * 0.84],
                          a1 % 360, (a1 + step * 0.55) % 360,
                          fill=C.CYAN + (150 - 26 * k,), width=2)
                track(fx - rr - 4, fy - rr * 0.84 - 4, rr * 2 + 8, rr * 1.68 + 8)

        # 图标
        for s in sorted(self.sprites, key=lambda z: z.scale):
            img = s.image()
            w = img.width
            # 运动残影
            if s.energy > 0.25:
                for k, (hx, hy) in enumerate(s._hist):
                    ghost = img.resize((max(1, int(w * (0.94 - 0.05 * k))),) * 2, Image.BILINEAR)
                    ghost.putalpha(ghost.getchannel("A").point(lambda v, k=k: int(v * (0.11 - 0.025 * k))))
                    paste(ghost, hx - ghost.width / 2, hy - ghost.height / 2)
            paste(img, s.x - w / 2, s.y - w / 2)

            # 名字（只在静止归位时显示，避免糊成一片）
            if (s.label and self.mode == self.IDLE and 0.96 < s.scale < 1.06
                    and (abs(s.vx) + abs(s.vy)) < 90):
                lab = s.label
                paste(lab, s.x - lab.width / 2, s.y + self.icon_px * s.scale / 2 + 3)

            # 锁定准星（只标最近的一个，避免满屏小方框）
            if s is near and nd < C.PET_RING * 1.4 and self.mode in (self.IDLE, self.PUSH):
                self._draw_reticle(d, s, min(1.0, 1 - nd / (C.PET_RING * 1.4)))
                track(s.x - 40, s.y - 40, 80, 80)

        # 粒子
        for p in self.sparks:
            a = p.life / p.max_life
            dot = self.dot.get(p.color, self.dot[C.CYAN])
            sz = max(3, int(p.size * (0.45 + 0.9 * a)))
            img = dot.resize((sz, sz), Image.BILINEAR)
            if a < 0.98:
                img = img.copy()
                img.putalpha(img.getchannel("A").point(lambda v, a=a: int(v * a)))
            paste(img, p.x - sz / 2, p.y - sz / 2)

        # 冲击波（直接画椭圆，保证任意尺寸都锐利）
        for w in self.waves:
            a = w.life / w.max_life
            r = w.r
            if r < 3:
                continue
            glow_a = int(70 * a * a)
            if glow_a > 2:
                d.ellipse([w.x - r, w.y - r * 0.92, w.x + r, w.y + r * 0.92],
                          outline=w.color + (glow_a,), width=max(2, int(w.width * 4 * a) + 3))
            d.ellipse([w.x - r, w.y - r * 0.92, w.x + r, w.y + r * 0.92],
                      outline=w.color + (int(235 * a * a),), width=max(1, int(w.width * (0.5 + 0.7 * a))))
            track(w.x - r - 8, w.y - r * 0.92 - 8, r * 2 + 16, r * 1.84 + 16)

        # 桌宠
        self._draw_pet(canvas, paste, d)

        # HUD
        self._draw_hud(canvas, paste)

        if ok[0]:
            self.dirty = (box[0] - 8, box[1] - 8, box[2] + 8, box[3] + 8)
        else:
            self.dirty = None

    def _draw_reticle(self, d, s: IconSprite, a: float) -> None:
        r = self.icon_px * s.scale / 2 + 9
        ln = 7
        col = C.CYAN + (int(200 * a),)
        x, y = s.x, s.y
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            cx, cy = x + sx * r, y + sy * r
            d.line([(cx, cy), (cx - sx * ln, cy)], fill=col, width=2)
            d.line([(cx, cy), (cx, cy - sy * ln)], fill=col, width=2)

    def _draw_pet(self, canvas, paste, d) -> None:
        pet = self.pet
        S = C.PET_SIZE
        # 拖尾
        for k, (tx, ty, life) in enumerate(pet.trail):
            if life < 0.12:
                continue
            sz = int(S * 0.6 * (k / len(pet.trail)) ** 0.7) + 6
            img = self.dot[C.CYAN].resize((sz, sz), Image.BILINEAR).copy()
            img.putalpha(img.getchannel("A").point(lambda v, life=life: int(v * life * 0.55)))
            paste(img, tx - sz / 2, ty - sz / 2)

        pulse = 1.0 + 0.08 * math.sin(self.t * 3.2) + 0.30 * pet.pulse
        # 外光晕
        au = int(S * 2.9 * pulse)
        aura = self.aura.resize((au, au), Image.BILINEAR)
        paste(aura, pet.x - au / 2, pet.y - au / 2)

        # 深色球体（提升对比）
        orb_s = int(S * 1.15 * pulse)
        orb = self.orb.resize((orb_s, orb_s), Image.BILINEAR)
        paste(orb, pet.x - orb_s / 2, pet.y - orb_s / 2)

        # 球体轮廓光 + 内亮
        rr = orb_s / 2 * 0.93
        d.ellipse([pet.x - rr, pet.y - rr, pet.x + rr, pet.y + rr],
                  outline=C.CYAN + (200,), width=2)
        inner = int(orb_s * 0.86)
        glow_in = self.aura_w.resize((inner, inner), Image.BILINEAR).copy()
        glow_in.putalpha(glow_in.getchannel("A").point(lambda v: int(v * 0.55)))
        paste(glow_in, pet.x - inner / 2, pet.y - inner / 2)

        # 旋转能量弧
        r = S * 0.68 * pulse
        bb = [pet.x - r, pet.y - r, pet.x + r, pet.y + r]
        for k in range(3):
            st = math.degrees(self.t * 2.2 + k * 2.094) % 360
            d.arc(bb, st, (st + 54) % 360, fill=C.CYAN + (215,), width=3)
        r2 = S * 0.92 * pulse
        bb2 = [pet.x - r2, pet.y - r2, pet.x + r2, pet.y + r2]
        st2 = math.degrees(-self.t * 1.5) % 360
        d.arc(bb2, st2, (st2 + 30) % 360, fill=C.MAGENTA + (170,), width=2)
        st3 = (st2 + 180) % 360
        d.arc(bb2, st3, (st3 + 18) % 360, fill=C.MAGENTA + (120,), width=2)

        # 核心光
        core = int(S * 0.52 * pulse)
        pill = self.dot[C.CYAN].resize((core, core), Image.BILINEAR)
        paste(pill, pet.x - core / 2, pet.y - core / 2)
        core2 = int(S * 0.30 * pulse)
        pill2 = self.dot[C.WHITE].resize((core2, core2), Image.BILINEAR)
        paste(pill2, pet.x - core2 / 2, pet.y - core2 / 2)

        # 眼睛
        if pet.blink > 0.12:
            ex = pet.eye[0] * 6
            ey = pet.eye[1] * 5
            for sx in (-1, 1):
                cx = pet.x + sx * 12 + ex
                cy = pet.y - 1 + ey
                d.ellipse([cx - 6, cy - 8, cx + 6, cy + 8], fill=(6, 20, 36, 245))
                d.ellipse([cx - 3, cy - 5, cx + 2, cy + 1], fill=C.CYAN + (255,))
        else:
            for sx in (-1, 1):
                cx = pet.x + sx * 12 + pet.eye[0] * 6
                cy = pet.y + pet.eye[1] * 5
                d.line([(cx - 6, cy), (cx + 6, cy)], fill=(150, 235, 255, 245), width=3)

    def _draw_hud(self, canvas, paste) -> None:
        mode_txt = {
            self.IDLE: "引力跟随  GRAVITY",
            self.VORTEX: "奇点收缩  SINGULARITY",
            self.BURST: "星爆扩散  SUPERNOVA",
            self.PUSH: "脉冲推移  PULSE",
        }[self.mode]
        x0, y0 = self._hud_pos()
        pad = 16
        panel_w, panel_h = 452, 176

        if self._hud_static is None:
            base = Image.new("RGBA", (panel_w, panel_h), (5, 14, 26, 216))
            pd = ImageDraw.Draw(base)
            pd.rounded_rectangle([0, 0, panel_w - 1, panel_h - 1], radius=10,
                                 outline=C.CYAN + (120,), width=1)
            for cx, cy, sx, sy in ((0, 0, 1, 1), (panel_w - 1, 0, -1, 1),
                                   (0, panel_h - 1, 1, -1), (panel_w - 1, panel_h - 1, -1, -1)):
                pd.line([(cx, cy), (cx + sx * 16, cy)], fill=C.CYAN + (220,), width=2)
                pd.line([(cx, cy), (cx, cy + sy * 16)], fill=C.CYAN + (220,), width=2)
            pd.text((pad, 13), "图标风暴", font=get_font(20), fill=C.WHITE + (255,))
            base.alpha_composite(self.text("ICONSTORM", 12, C.CYAN + (210,), mono=True), (pad + 90, 21))
            base.alpha_composite(self.text("ENERGY", 11, (120, 190, 215, 220), mono=True), (pad, 103))
            base.alpha_composite(self.text("F 握拳 · O 张开 · 方向键 推 · 空格 脉冲 · ESC 退出", 13,
                                           (132, 182, 204, 235)), (pad, 142))
            self._hud_static = base

        panel = self._hud_static.copy()
        pd = ImageDraw.Draw(panel)
        pd.text((pad, 45), mode_txt, font=get_font(16), fill=C.CYAN + (255,))
        info = f"ICONS {self.total}   FPS {int(self.fps)}"
        panel.alpha_composite(self.text(info, 12, (150, 210, 235, 230), mono=True), (pad, 75))
        pd.text((pad + 158, 73), self.gesture_name, font=get_font(13), fill=C.CYAN + (235,))

        bar_w = panel_w - pad * 2 - 68
        pd.rounded_rectangle([pad + 68, 105, pad + 68 + bar_w, 114], radius=4,
                             fill=(20, 44, 60, 200))
        load = min(1.0, 0.12 + len(self.sparks) / 260.0 + 0.35 * (self.mode != self.IDLE))
        seg = bar_w / 20
        for k in range(20):
            if k / 20 > load:
                break
            seg_x = pad + 70 + k * seg
            pd.rectangle([seg_x, 106, seg_x + seg - 3, 113],
                         fill=(C.CYAN if k % 2 else C.MAGENTA) + (225,))

        paste(panel, x0, y0)

    def _hud_pos(self) -> tuple[int, int]:
        """面板固定贴在主屏工作区右下角（左上角被图标列占着）。"""
        try:
            from .overlay import work_area
            left, top, right, bottom = work_area()
            return (max(6, right - 452 - 26 - self.ov.x),
                    max(20, bottom - 176 - 22 - self.ov.y))
        except Exception:
            return self.W - 478, self.H - 206