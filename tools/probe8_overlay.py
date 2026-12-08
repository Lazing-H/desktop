import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFilter, ImageGrab
from app.overlay import Overlay

ov = Overlay()
W, H = ov.size
print("overlay size", W, H, "at", ov.x, ov.y)

def glow_ring(size, color, width=6, blur=8):
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = size // 2 - blur - width
    d.ellipse([size // 2 - r, size // 2 - r, size // 2 + r, size // 2 + r], outline=color, width=width)
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(g, layer)

ring = glow_ring(320, (56, 245, 255, 235), 8, 14)
dot = glow_ring(90, (255, 63, 216, 240), 6, 10)

for k in range(30):
    ov.clear()
    cx = 600 + int(240 * math.cos(k * 0.21))
    cy = 500 + int(160 * math.sin(k * 0.21))
    ov.canvas.alpha_composite(ring, (cx - 160, cy - 160))
    ov.canvas.alpha_composite(dot, (900 + int(120 * math.sin(k * 0.3)) - 45, 420))
    d = ImageDraw.Draw(ov.canvas)
    d.line([(cx, cy), (900, 420)], fill=(120, 200, 255, 160), width=2)
    d.text((60, 900), "ICONSTORM  TEST  " + str(k), fill=(0, 255, 255, 255))
    ov.commit()
    time.sleep(0.03)

time.sleep(0.3)
shot = ImageGrab.grab(bbox=(0, 0, min(W, 1920), min(H, 1100)))
shot = shot.resize((shot.width // 2, shot.height // 2), Image.LANCZOS)
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp_overlay.png")
shot.save(out)
ov.close()
print("saved", out)