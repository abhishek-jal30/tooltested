"""Stage 5: title/bullet slides for every scene (shown when there is no screen demo)."""
from PIL import Image, ImageDraw

from .draw import font, gradient, wrap


def run(run, cfg):
    w, h = cfg["video"]["width"], cfg["video"]["height"]
    head_f, body_f = font(int(h * 0.075)), font(int(h * 0.048))
    bg = gradient(w, h)
    for s in run.load("script.json"):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        y = int(h * 0.16)
        for line in wrap(d, s["heading"], head_f, int(w * 0.8)):
            d.text((int(w * 0.08), y), line, font=head_f, fill=(255, 255, 255))
            y += int(h * 0.09)
        y += int(h * 0.04)
        for bullet in s.get("on_screen", []):
            for i, line in enumerate(wrap(d, bullet, body_f, int(w * 0.78))):
                d.text((int(w * 0.08), y), ("•  " if i == 0 else "    ") + line, font=body_f, fill=(190, 200, 255))
                y += int(h * 0.065)
            y += int(h * 0.02)
        img.save(run.p("frames", f"scene_{s['id']:02d}.png"))
