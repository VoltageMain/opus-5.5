import base64
import io
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "src", "opus55_pet.py")
OUT = os.path.join(ROOT, "opus55_pet.plugin")
BASE = os.path.join(ROOT, "opus55", "assets", "packs", "opus55", "poses")

names = [
    "idle_stand", "idle_blink", "idle_look", "idle_signature",
    "walk_l_1", "walk_l_2", "walk_l_3", "walk_r_1", "walk_r_2", "walk_r_3",
    "fall", "jump_crouch", "jump_air", "land_hard", "land_flop",
    "drag_hang", "drag_swing_l", "drag_swing_r",
    "attention_1", "attention_2", "celebrate_1", "celebrate_2",
    "thinking_1", "thinking_2", "grateful", "error_1", "error_2", "error_3",
]

CANVAS = 256
FLOOR = int(round(CANVAS * 0.965))
MAX_H = 240
MAX_W = 248

parts = []
for name in names:
    path = os.path.join(BASE, name + ".png")
    image = Image.open(path).convert("RGBA")
    bbox = image.getbbox()
    if bbox:
        image = image.crop(bbox)
    scale = min(MAX_H / image.height, MAX_W / image.width, 1.0)
    width = max(1, int(round(image.width * scale)))
    height = max(1, int(round(image.height * scale)))
    image = image.resize((width, height), Image.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    canvas.alpha_composite(image, ((CANVAS - width) // 2, FLOOR - height))
    buffer = io.BytesIO()
    canvas.save(buffer, "PNG", optimize=True)
    parts.append('    "%s": "%s"' % (name, base64.b64encode(buffer.getvalue()).decode("ascii")))

block = "POSES_B64 = {\n" + ",\n".join(parts) + "\n}"
source = open(TEMPLATE, encoding="utf-8").read()
if "POSES_B64 = {}" not in source:
    raise SystemExit("POSES_B64 placeholder not found")
source = source.replace("POSES_B64 = {}", block, 1)
open(OUT, "w", encoding="utf-8").write(source)
print("built %s (%d bytes)" % (OUT, len(source.encode("utf-8"))))
