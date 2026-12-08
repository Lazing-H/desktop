import sys, os
from PIL import Image
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for tag in sys.argv[1:] or ["01_idle", "02_vortex", "03_burst", "04_push", "05_return"]:
    p = os.path.join(base, f".demo_{tag}.png")
    if not os.path.exists(p):
        continue
    im = Image.open(p).convert("RGB")
    im = im.crop((0, 0, 1500, im.height))
    im = im.resize((1200, int(im.height * 1200 / im.width)), Image.LANCZOS)
    out = os.path.join(base, f".view_{tag}.jpg")
    im.save(out, quality=88)
    print(out)