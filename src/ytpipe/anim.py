"""Free 2D cartoon animation drawn in code (Pillow + ffmpeg): no paid services, no AI models.

Characters are parametric puppets that breathe, blink, act (talk, namaste, bow, walk, sit, offer,
bless, point, sweep, play flute), and the speaker's mouth follows the loudness of the narration.
Backgrounds are drawn once per scene, with live elements (diyas, stars, birds, clouds, water).
Frames stream straight into ffmpeg; scenes render in parallel processes.
"""
import math
import random
import subprocess
from array import array
from dataclasses import dataclass, field, replace

from PIL import Image, ImageDraw, ImageFilter

SS = 2  # supersampling: draw at 2x, downscale for smooth edges
INK = (45, 30, 26)


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


class SafeDraw:
    """ImageDraw wrapper that accepts boxes given in any corner order (mirrored characters flip them)."""

    def __init__(self, d):
        self._d = d

    @staticmethod
    def _box(xy):
        x0, y0, x1, y1 = xy
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]

    def ellipse(self, xy, **kw):
        self._d.ellipse(self._box(xy), **kw)

    def rectangle(self, xy, **kw):
        self._d.rectangle(self._box(xy), **kw)

    def rounded_rectangle(self, xy, **kw):
        self._d.rounded_rectangle(self._box(xy), **kw)

    def arc(self, xy, start, end, **kw):
        self._d.arc(self._box(xy), start, end, **kw)

    def chord(self, xy, start, end, **kw):
        self._d.chord(self._box(xy), start, end, **kw)

    def __getattr__(self, name):
        return getattr(self._d, name)


# ---------------------------------------------------------------- audio -> mouth

def loudness(audio_path: str, fps: int) -> list[float]:
    """Per-frame loudness 0..1 from the narration (decoded by ffmpeg), smoothed for a natural mouth."""
    rate = 16000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", str(rate),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    pcm = array("h", raw[: len(raw) // 2 * 2])
    step = rate // fps
    vals = []
    for i in range(0, len(pcm), step):
        chunk = pcm[i:i + step]
        vals.append(math.sqrt(sum(x * x for x in chunk) / max(len(chunk), 1)))
    peak = sorted(vals)[int(len(vals) * 0.95)] if vals else 1
    out, prev = [], 0.0
    for v in vals:
        x = min(v / max(peak, 1), 1.0)
        x = 0.0 if x < 0.12 else x
        prev = prev * 0.45 + x * 0.55
        out.append(prev)
    return out


# ---------------------------------------------------------------- characters

@dataclass
class Look:
    skin: tuple = (222, 172, 130)
    hair: tuple = (25, 20, 20)
    hair_style: str = "short"       # short | bun | long | jata | none
    outfit: str = "kurta"           # kurta | saree | dhoti | robe | tiger
    cloth: tuple = (232, 178, 40)   # main garment
    cloth2: tuple = (200, 40, 40)   # border / lower garment / sash
    height: float = 1.0             # child ~0.62, adult 1.0
    bare_chest: bool = False        # dhoti/tiger wearers: skin torso + sash
    glasses: bool = False
    tilak: str = "dot"              # dot | vaishnav | shaiva | none
    beard: tuple | None = None
    mala: bool = False
    crown: str = ""                 # "" | gold | small
    feather: bool = False
    moon: bool = False
    snake: bool = False
    halo: bool = False              # divine glow
    monkey: bool = False
    lion: bool = False              # Narasimha: mane and lion face
    jewels: bool = False
    prop: str = ""                  # bow | mace | trishul | flute | kamandal | staff | ""


CAST = {
    "Gopu": Look(skin=(214, 160, 116), outfit="kurta", cloth=(236, 180, 40), cloth2=(120, 84, 56), height=0.62),
    "Dadi": Look(skin=(206, 156, 118), hair=(228, 228, 232), hair_style="bun", outfit="saree",
                 cloth=(246, 244, 236), cloth2=(190, 30, 40), height=0.9, glasses=True, mala=True),
    "Shri Ram": Look(skin=(80, 125, 195), hair=(20, 20, 40), hair_style="long", outfit="dhoti", bare_chest=True,
                     cloth=(250, 196, 50), cloth2=(235, 120, 30), height=1.06, crown="gold", tilak="vaishnav",
                     halo=True, jewels=True, prop="bow"),
    "Lakshman": Look(skin=(232, 190, 150), hair=(20, 20, 30), hair_style="long", outfit="dhoti", bare_chest=True,
                     cloth=(240, 150, 40), cloth2=(200, 60, 40), height=1.02, crown="small", tilak="vaishnav",
                     jewels=True, prop="bow"),
    "Sita": Look(skin=(236, 196, 160), hair=(25, 20, 25), hair_style="long", outfit="saree",
                 cloth=(230, 90, 60), cloth2=(250, 200, 60), height=0.94, crown="small", jewels=True, halo=True),
    "Shri Krishna": Look(skin=(70, 110, 200), hair=(15, 15, 35), hair_style="long", outfit="dhoti", bare_chest=True,
                         cloth=(252, 206, 40), cloth2=(230, 80, 120), height=0.98, crown="gold", feather=True,
                         tilak="vaishnav", halo=True, jewels=True, prop="flute"),
    "Mahadev": Look(skin=(160, 178, 205), hair=(50, 40, 40), hair_style="jata", outfit="tiger", bare_chest=True,
                    cloth=(232, 150, 50), cloth2=(160, 110, 80), height=1.08, tilak="shaiva", moon=True,
                    snake=True, mala=True, halo=True, prop="trishul"),
    "Hanuman": Look(skin=(225, 110, 60), hair=(225, 110, 60), hair_style="none", outfit="dhoti", bare_chest=True,
                    cloth=(240, 60, 40), cloth2=(250, 190, 40), height=1.0, crown="gold", tilak="vaishnav",
                    monkey=True, halo=True, jewels=True, prop="mace"),
    "Shabari": Look(skin=(168, 118, 88), hair=(236, 236, 236), hair_style="bun", outfit="saree",
                    cloth=(176, 126, 84), cloth2=(112, 70, 44), height=0.84, tilak="none", mala=True),
    "Rishi": Look(skin=(196, 146, 108), hair=(236, 236, 236), hair_style="jata", outfit="robe",
                  cloth=(236, 120, 40), cloth2=(200, 90, 30), height=0.96, beard=(240, 240, 240), mala=True,
                  tilak="shaiva", prop="kamandal"),
    "Prahlad": Look(skin=(226, 176, 132), outfit="dhoti", bare_chest=True, cloth=(250, 200, 60),
                    cloth2=(230, 120, 40), height=0.62, crown="small", tilak="vaishnav", jewels=True, mala=True),
    "Hiranyakashipu": Look(skin=(176, 120, 90), hair=(30, 20, 20), hair_style="long", outfit="dhoti",
                           bare_chest=True, cloth=(120, 40, 60), cloth2=(70, 30, 50), height=1.1, crown="gold",
                           tilak="none", beard=(30, 20, 20), jewels=True, prop="mace"),
    "Holika": Look(skin=(196, 140, 104), hair=(25, 20, 20), hair_style="long", outfit="saree",
                   cloth=(110, 60, 120), cloth2=(230, 170, 50), height=0.96, tilak="dot", jewels=True),
    "Narasimha": Look(skin=(236, 170, 70), hair=(210, 120, 30), hair_style="none", outfit="dhoti", bare_chest=True,
                      cloth=(250, 200, 50), cloth2=(220, 60, 40), height=1.12, crown="gold", tilak="vaishnav",
                      lion=True, halo=True, jewels=True),
    "Sudama": Look(skin=(180, 132, 98), hair=(40, 30, 30), hair_style="none", outfit="dhoti", bare_chest=True,
                   cloth=(236, 230, 210), cloth2=(200, 180, 140), height=0.95, tilak="vaishnav", mala=True,
                   prop="staff"),
    "Sudama's Wife": Look(skin=(190, 140, 104), hair=(30, 20, 20), hair_style="bun", outfit="saree",
                          cloth=(200, 120, 80), cloth2=(150, 80, 50), height=0.88, tilak="dot"),
    "Rukmini": Look(skin=(236, 196, 160), hair=(25, 20, 25), hair_style="long", outfit="saree",
                    cloth=(220, 50, 90), cloth2=(250, 200, 60), height=0.94, crown="small", jewels=True, halo=True),
    "Villager": Look(skin=(190, 140, 100), outfit="kurta", cloth=(90, 140, 190), cloth2=(240, 240, 230),
                     height=0.97, beard=(40, 30, 30)),
    "Villager Woman": Look(skin=(200, 148, 108), hair=(30, 20, 20), hair_style="bun", outfit="saree",
                           cloth=(60, 150, 120), cloth2=(240, 190, 50), height=0.9),
}
ACTIONS = ["idle", "talk", "namaste", "bow", "walk", "sit", "meditate", "offer", "bless", "point", "sweep",
           "flute", "kneel", "cry"]


def _limb(d, sx, sy, hx, hy, width, color, hand, max_len):
    """Straight 'noodle' arm from shoulder towards the hand target, never longer than max_len."""
    dx, dy = hx - sx, hy - sy
    dist = math.hypot(dx, dy) or 1
    if dist > max_len:
        hx, hy = sx + dx / dist * max_len, sy + dy / dist * max_len
    d.line([(sx, sy), (hx, hy)], fill=color, width=int(width))
    d.ellipse([sx - width / 2, sy - width / 2, sx + width / 2, sy + width / 2], fill=color)
    r = width * 0.62
    d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=hand, outline=_shade(hand, 0.7), width=max(1, int(width * 0.08)))
    return hx, hy


def _prop(d, kind, hx, hy, H, f, t):
    lw = max(3, int(H * 0.012))
    if kind == "bow":
        d.arc([hx - H * 0.05, hy - H * 0.34, hx + H * 0.13, hy + H * 0.14], 270, 90, fill=(125, 72, 30), width=lw)
        d.line([(hx + H * 0.04, hy - H * 0.33), (hx + H * 0.04, hy + H * 0.13)], fill=(240, 236, 220), width=2)
    elif kind == "mace":
        d.line([(hx, hy), (hx, hy - H * 0.28)], fill=(200, 150, 40), width=lw)
        d.ellipse([hx - H * 0.07, hy - H * 0.42, hx + H * 0.07, hy - H * 0.26], fill=(240, 190, 40),
                  outline=(180, 120, 20), width=lw // 2)
    elif kind == "trishul":
        d.line([(hx, hy + H * 0.25), (hx, hy - H * 0.45)], fill=(120, 110, 100), width=lw)
        top = hy - H * 0.45
        d.line([(hx, top), (hx, top - H * 0.09)], fill=(200, 200, 210), width=lw)
        for s in (-1, 1):
            d.arc([hx + s * H * 0.06 - H * 0.06, top - H * 0.1, hx + s * H * 0.06 + H * 0.06, top + H * 0.02],
                  90 if s > 0 else 0, 180 if s > 0 else 90, fill=(200, 200, 210), width=lw)
        d.ellipse([hx - H * 0.025, top + H * 0.03, hx + H * 0.025, top + H * 0.07], fill=(180, 40, 40))  # damru hint
    elif kind == "kamandal":
        d.ellipse([hx - H * 0.04, hy, hx + H * 0.04, hy + H * 0.07], fill=(130, 80, 40))
        d.arc([hx - H * 0.03, hy - H * 0.03, hx + H * 0.03, hy + H * 0.03], 180, 360, fill=(110, 70, 30), width=lw // 2)
    elif kind == "staff":
        d.line([(hx, hy - H * 0.2), (hx, hy + H * 0.45)], fill=(120, 80, 40), width=lw)
    elif kind == "broom":
        bx = hx + f * H * 0.05
        d.line([(hx, hy), (bx, hy + H * 0.32)], fill=(150, 110, 60), width=lw)
        for k in range(-3, 4):
            d.line([(bx, hy + H * 0.3), (bx + k * H * 0.02, hy + H * 0.4)], fill=(190, 160, 90), width=2)
    elif kind == "plate":
        d.chord([hx - H * 0.09, hy - H * 0.03, hx + H * 0.09, hy + H * 0.03], 0, 180, fill=(90, 140, 60))
        for k in range(5):
            bx = hx - H * 0.055 + k * H * 0.027
            d.ellipse([bx - H * 0.014, hy - H * 0.03, bx + H * 0.014, hy - H * 0.002], fill=(190, 40, 50))


def _hands(action, x, f, H, sh_y, neck_y, t, mouth, seed):
    """Hand targets (back, front) for an action. f: facing (+1 right, -1 left)."""
    sway = math.sin(t * 2.1 + seed) * H * 0.012
    idle_b = (x - f * H * 0.17, sh_y + H * 0.27 + sway)
    idle_f = (x + f * H * 0.17, sh_y + H * 0.27 - sway)
    if action in ("namaste", "bow", "meditate", "kneel"):
        p = (x + f * H * 0.03, neck_y + H * 0.1)
        return p, (p[0] + f * 1, p[1])
    if action == "talk":
        g = 0.5 + 0.5 * math.sin(t * 4.2 + seed)
        return idle_b, (x + f * H * (0.17 + 0.07 * g), sh_y + H * (0.2 - 0.12 * g * (0.4 + mouth)))
    if action == "bless":
        return idle_b, (x + f * H * 0.2, sh_y - H * 0.03 + math.sin(t * 2 + seed) * H * 0.008)
    if action == "point":
        return idle_b, (x + f * H * 0.3, sh_y - H * 0.06)
    if action == "offer":
        y = sh_y + H * 0.17 + math.sin(t * 1.6 + seed) * H * 0.006
        return (x + f * H * 0.16, y), (x + f * H * 0.26, y)
    if action == "sweep":
        k = math.sin(t * 3.2 + seed)
        return (x + f * H * (0.08 + 0.05 * k), sh_y + H * 0.18), (x + f * H * (0.16 + 0.05 * k), sh_y + H * 0.27)
    if action == "flute":
        return (x + f * H * 0.12, neck_y - H * 0.01), (x + f * H * 0.24, neck_y + H * 0.005)
    if action == "cry":
        return idle_b, (x + f * H * 0.05, neck_y - H * 0.08)
    if action == "walk":
        k = math.sin(t * 6 + seed)
        return (x - f * H * (0.1 + 0.08 * k), sh_y + H * 0.27), (x + f * H * (0.1 + 0.08 * k), sh_y + H * 0.27)
    return idle_b, idle_f


def draw_character(d: ImageDraw.ImageDraw, look: Look, x: float, ground: float, unit: float, t: float,
                   mouth: float = 0.0, facing: int = 1, seed: int = 0, action: str = "idle"):
    """x, ground: feet position. unit: pixels for an adult's full height. mouth: 0 (shut) .. 1 (wide)."""
    f = 1 if facing >= 0 else -1
    H = unit * look.height
    drop = {"sit": 0.36, "meditate": 0.36, "kneel": 0.2, "bow": 0.04}.get(action, 0.0) * H
    breathe = math.sin(t * 2 * math.pi * 0.35 + seed) * H * 0.008
    bounce = abs(math.sin(t * 6 + seed)) * H * 0.012 if action == "walk" else 0
    head_r = H * 0.105
    hip_y = ground - H * 0.45 + drop - bounce
    neck_y = ground - H * 0.78 + breathe + drop - bounce
    lean = f * H * 0.05 if action == "bow" else 0
    head_cx = x + lean
    head_cy = neck_y - head_r * 0.95 + (H * 0.03 if action in ("bow", "cry") else 0)
    tilt = math.sin(t * 1.3 + seed) * 0.03 + mouth * 0.05 * math.sin(t * 3 + seed)
    if action in ("bow", "cry"):
        tilt += f * 0.18
    body_w = H * 0.22
    line = max(2, int(H * 0.006))
    upper = look.skin if look.bare_chest else look.cloth

    if look.halo:
        g = 1 + 0.04 * math.sin(t * 2 + seed)
        r = head_r * 1.9 * g
        d.ellipse([head_cx - r, head_cy - r, head_cx + r, head_cy + r], fill=(255, 226, 120))
        r2 = head_r * 1.55 * g
        d.ellipse([head_cx - r2, head_cy - r2, head_cx + r2, head_cy + r2], fill=(255, 240, 175))

    if look.monkey:  # tail: a curl rising behind the back
        wag = math.sin(t * 1.5 + seed) * H * 0.02
        pts = [(x - f * (H * 0.08 + H * 0.2 * k / 10 + math.sin(k / 10 * 3.0) * H * 0.06), hip_y - H * 0.5 * k / 10 + wag * k / 10)
               for k in range(11)]
        d.line(pts, fill=_shade(look.skin, 0.92), width=int(H * 0.022), joint="curve")
    if look.hair_style in ("long", "jata"):  # back hair sits behind the body
        top = head_cy + head_r * 0.1
        d.polygon([(head_cx - head_r * 1.05, top), (head_cx + head_r * 1.05, top),
                   (head_cx + head_r * 1.25, top + head_r * 2.0), (head_cx - head_r * 1.25, top + head_r * 2.0)],
                  fill=look.hair)

    # ---- legs / lower garment
    if action in ("sit", "meditate", "kneel"):
        low = look.cloth if look.outfit in ("saree", "robe", "dhoti") else look.cloth2
        bottom = ground if action == "kneel" else hip_y + H * 0.1
        d.rounded_rectangle([x - body_w * 0.95, hip_y - H * 0.02, x + body_w * 0.95, bottom],
                            radius=int(H * 0.05), fill=low, outline=_shade(low, 0.6), width=line)
    elif look.outfit in ("saree", "robe"):
        d.polygon([(x - body_w * 0.62, ground), (x + body_w * 0.62, ground),
                   (x + body_w * 0.5, hip_y), (x - body_w * 0.5, hip_y)], fill=look.cloth,
                  outline=_shade(look.cloth, 0.6), width=line)
        for k in range(1, 4):
            px = x - body_w * 0.15 + k * body_w * 0.1
            d.line([(px, hip_y + H * 0.08), (px + body_w * 0.04, ground - H * 0.03)],
                   fill=_shade(look.cloth, 0.82), width=max(2, int(H * 0.004)))
        d.rectangle([x - body_w * 0.62, ground - H * 0.03, x + body_w * 0.62, ground], fill=look.cloth2)
    else:
        swing = math.sin(t * 6 + seed) * H * 0.06 if action == "walk" else 0
        leg_col = look.skin if look.outfit in ("tiger",) else (look.cloth if look.outfit == "dhoti" else look.cloth2)
        for s, sw in ((-1, swing), (1, -swing)):
            fx = x + s * body_w * 0.2 + sw
            d.line([(x + s * body_w * 0.15, hip_y), (fx, ground - H * 0.02)], fill=leg_col, width=int(body_w * 0.34))
            d.ellipse([fx - body_w * 0.17 + f * body_w * 0.04, ground - H * 0.035,
                       fx + body_w * 0.17 + f * body_w * 0.04, ground + H * 0.005], fill=look.skin)
        if look.outfit == "dhoti":  # dhoti drape over the legs
            d.polygon([(x - body_w * 0.55, hip_y - H * 0.02), (x + body_w * 0.55, hip_y - H * 0.02),
                       (x + body_w * 0.42, hip_y + H * 0.3), (x - body_w * 0.42, hip_y + H * 0.3)],
                      fill=look.cloth, outline=_shade(look.cloth, 0.65), width=line)
            d.line([(x, hip_y), (x + f * body_w * 0.05, hip_y + H * 0.3)], fill=_shade(look.cloth, 0.75), width=line)
        if look.outfit == "tiger":
            d.polygon([(x - body_w * 0.6, hip_y - H * 0.02), (x + body_w * 0.6, hip_y - H * 0.02),
                       (x + body_w * 0.5, hip_y + H * 0.22), (x - body_w * 0.5, hip_y + H * 0.22)], fill=look.cloth)
            for k in range(4):
                sx = x - body_w * 0.4 + k * body_w * 0.27
                d.line([(sx, hip_y + H * 0.02), (sx + body_w * 0.08, hip_y + H * 0.16)], fill=INK, width=line * 2)

    # ---- arms (back arm behind torso)
    sh_y = neck_y + head_r * 0.45
    top_w = body_w * 0.5
    arm_w, arm_len = H * 0.055, H * 0.33
    sleeve = look.skin if look.bare_chest else _shade(look.cloth, 0.86)
    (bx, by), (fx2, fy2) = _hands(action, x, f, H, sh_y, neck_y, t, mouth, seed)
    back_sh = (x - f * top_w * 1.0, sh_y)
    front_sh = (x + f * top_w * 1.0, sh_y)
    _limb(d, *back_sh, bx, by, arm_w, _shade(sleeve, 0.9), _shade(look.skin, 0.92), arm_len)

    # ---- torso
    bot_w = body_w * (0.62 if look.outfit in ("kurta", "robe") else 0.5)
    torso_bottom = hip_y + (H * 0.12 if look.outfit == "kurta" else 0.0)
    d.polygon([(x - top_w, neck_y + head_r * 0.25), (x + top_w, neck_y + head_r * 0.25),
               (x + bot_w, torso_bottom), (x - bot_w, torso_bottom)], fill=upper,
              outline=_shade(upper, 0.62), width=line)
    if look.outfit == "saree":
        d.polygon([(x + top_w, neck_y + head_r * 0.25), (x + top_w * 0.4, neck_y + head_r * 0.25),
                   (x - bot_w, hip_y), (x - bot_w * 0.4, hip_y)], fill=look.cloth2)
    if look.bare_chest:  # angavastram / sash
        d.polygon([(x - top_w, neck_y + head_r * 0.3), (x - top_w * 0.55, neck_y + head_r * 0.3),
                   (x + bot_w, hip_y - H * 0.05), (x + bot_w * 0.6, hip_y)], fill=look.cloth2)
    if look.jewels:
        d.arc([x - top_w * 0.75, neck_y - head_r * 0.1, x + top_w * 0.75, neck_y + H * 0.12], 20, 160,
              fill=(245, 200, 60), width=max(3, int(H * 0.012)))
    if look.mala:
        d.arc([x - top_w * 0.7, neck_y - head_r * 0.2, x + top_w * 0.7, neck_y + H * 0.2], 20, 160,
              fill=(120, 60, 30), width=max(2, int(H * 0.009)))
    if look.snake:
        d.arc([x - top_w * 0.9, neck_y - head_r * 0.35, x + top_w * 0.9, neck_y + H * 0.08], 10, 170,
              fill=(60, 130, 70), width=max(4, int(H * 0.016)))
        d.ellipse([x + top_w * 0.75, neck_y - H * 0.01, x + top_w * 1.0, neck_y + H * 0.03], fill=(60, 130, 70))
    if look.beard:  # long rishi beard over the chest
        d.polygon([(head_cx - head_r * 0.7, head_cy + head_r * 0.5), (head_cx + head_r * 0.7, head_cy + head_r * 0.5),
                   (head_cx, neck_y + H * 0.14)], fill=look.beard)

    # ---- front arm + props
    hand = look.skin
    if action == "kneel" and look.outfit != "saree":
        pass
    hx, hy = _limb(d, *front_sh, fx2, fy2, arm_w, sleeve, hand, arm_len)
    prop = look.prop
    if action == "offer":
        _prop(d, "plate", (bx + hx) / 2, hy - H * 0.01, H, f, t)
        prop = ""
    if action == "sweep":
        _prop(d, "broom", hx, hy, H, f, t)
        prop = ""
    if prop == "flute" and action in ("flute", "idle", "talk"):
        if action == "flute":
            d.line([(head_cx + f * head_r * 0.2, head_cy + head_r * 0.55), (hx + f * H * 0.12, hy + H * 0.01)],
                   fill=(130, 70, 30), width=max(3, int(H * 0.012)))
        else:
            _prop(d, "staff", hx, hy, H * 0.4, f, t)
    elif prop in ("bow", "mace", "trishul", "kamandal") and action not in ("namaste", "bow", "meditate", "kneel"):
        _prop(d, prop, bx if prop in ("bow", "trishul") else hx, by if prop in ("bow", "trishul") else hy, H, f, t)

    # ---- neck + head
    d.rectangle([head_cx - head_r * 0.28, neck_y - head_r * 0.3, head_cx + head_r * 0.28, neck_y + head_r * 0.35],
                fill=look.skin)
    hx0, hy0 = head_cx, head_cy

    def P(px, py):
        s, c = math.sin(tilt), math.cos(tilt)
        dx, dy = px - hx0, py - hy0
        return hx0 + dx * c - dy * s, hy0 + dx * s + dy * c

    def ell(cx, cy, rx, ry, **kw):
        cx, cy = P(cx, cy)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], **kw)

    if look.hair_style == "bun":
        ell(hx0 - f * head_r * 0.78, hy0 - head_r * 0.5, head_r * 0.42, head_r * 0.42, fill=look.hair)
    if look.hair_style == "jata":  # top knot
        ell(hx0, hy0 - head_r * 1.25, head_r * 0.48, head_r * 0.55, fill=look.hair)
    if look.lion:  # mane: a ring of soft points around the face
        pts = []
        for k in range(24):
            a = k / 24 * 2 * math.pi
            r = head_r * (1.62 if k % 2 else 1.3)
            pts.append(P(hx0 + math.cos(a) * r, hy0 + head_r * 0.15 + math.sin(a) * r))
        d.polygon(pts, fill=look.hair)
    ear_r = head_r * (0.32 if look.monkey else 0.26 if look.lion else 0.18)
    for s in (-1, 1):
        ell(hx0 + s * head_r * 0.98, hy0 + head_r * 0.05, ear_r, ear_r * (1 if look.monkey else 1.3),
            fill=look.skin, outline=_shade(look.skin, 0.65), width=line)
    ell(hx0, hy0, head_r, head_r * 1.06, fill=look.skin, outline=_shade(look.skin, 0.65), width=line)
    if look.lion:  # muzzle and nose
        ell(hx0, hy0 + head_r * 0.45, head_r * 0.6, head_r * 0.42, fill=(250, 225, 180),
            outline=_shade((250, 225, 180), 0.7), width=line)
        nx, ny = P(hx0, hy0 + head_r * 0.22)
        d.polygon([(nx - head_r * 0.16, ny - head_r * 0.06), (nx + head_r * 0.16, ny - head_r * 0.06),
                   (nx, ny + head_r * 0.12)], fill=(150, 80, 60))
    elif look.monkey:  # lighter face and muzzle
        ell(hx0, hy0 + head_r * 0.1, head_r * 0.78, head_r * 0.8, fill=(245, 200, 160))
        ell(hx0 + f * head_r * 0.05, hy0 + head_r * 0.5, head_r * 0.55, head_r * 0.38, fill=(250, 215, 180),
            outline=_shade((250, 215, 180), 0.7), width=line)
    else:
        blush = _mix(look.skin, (255, 90, 90), 0.15)
        for s in (-1, 1):
            ell(hx0 + s * head_r * 0.55, hy0 + head_r * 0.35, head_r * 0.16, head_r * 0.1, fill=blush)
    if look.hair_style in ("short", "bun", "long", "jata"):
        d.chord([*P(hx0 - head_r * 1.04, hy0 - head_r * 1.12), *P(hx0 + head_r * 1.04, hy0 + head_r * 0.5)],
                180, 360, fill=look.hair)
    if look.hair_style == "short":
        for k in range(5):
            fx = hx0 - head_r * 0.7 + k * head_r * 0.35
            d.polygon([P(fx - head_r * 0.2, hy0 - head_r * 0.6), P(fx + head_r * 0.2, hy0 - head_r * 0.6),
                       P(fx + head_r * 0.05, hy0 - head_r * 0.28)], fill=look.hair)
    if look.moon:
        cx, cy = P(hx0 + head_r * 0.35, hy0 - head_r * 1.45)
        d.chord([cx - head_r * 0.3, cy - head_r * 0.3, cx + head_r * 0.3, cy + head_r * 0.3], 200, 20,
                fill=(250, 250, 225))
    if look.crown:
        hgt = 2.05 if look.crown == "gold" else 1.6
        d.polygon([P(hx0 - head_r * 0.85, hy0 - head_r * 0.72), P(hx0 + head_r * 0.85, hy0 - head_r * 0.72),
                   P(hx0 + head_r * 0.68, hy0 - head_r * (hgt - 0.35)), P(hx0, hy0 - head_r * hgt),
                   P(hx0 - head_r * 0.68, hy0 - head_r * (hgt - 0.35))], fill=(242, 192, 40), outline=(180, 120, 20),
                  width=line)
        ell(hx0, hy0 - head_r * 1.15, head_r * 0.13, head_r * 0.13, fill=(200, 30, 60))
    if look.feather:
        cx, cy = P(hx0 + head_r * 0.45, hy0 - head_r * 1.75)
        d.ellipse([cx - head_r * 0.22, cy - head_r * 0.5, cx + head_r * 0.22, cy + head_r * 0.35], fill=(30, 130, 90))
        d.ellipse([cx - head_r * 0.12, cy - head_r * 0.2, cx + head_r * 0.12, cy + head_r * 0.08], fill=(40, 70, 170))

    # eyes: blink every few seconds; closed while meditating, crying or bowing
    rnd = random.Random(seed)
    period = 3.2 + rnd.random() * 1.5
    closed = action in ("meditate", "bow") or (t + rnd.random() * period) % period < 0.13
    ex = head_r * 0.36
    for s in (-1, 1):
        cx, cy = P(hx0 + s * ex, hy0 - head_r * 0.05)
        if closed:
            d.arc([cx - head_r * 0.15, cy - head_r * 0.1, cx + head_r * 0.15, cy + head_r * 0.08], 10, 170, fill=INK,
                  width=max(2, int(head_r * 0.06)))
        else:
            d.ellipse([cx - head_r * 0.16, cy - head_r * 0.2, cx + head_r * 0.16, cy + head_r * 0.2], fill=(255, 255, 255))
            px = cx + f * head_r * 0.05
            d.ellipse([px - head_r * 0.09, cy - head_r * 0.1, px + head_r * 0.09, cy + head_r * 0.12], fill=INK)
            d.ellipse([px - head_r * 0.03, cy - head_r * 0.06, px + head_r * 0.01, cy - head_r * 0.02], fill=(255, 255, 255))
    if action == "cry":
        for s in (-1, 1):
            cx, cy = P(hx0 + s * ex, hy0 + head_r * 0.15 + (t * head_r * 0.6) % (head_r * 0.5))
            d.ellipse([cx - head_r * 0.05, cy - head_r * 0.07, cx + head_r * 0.05, cy + head_r * 0.07], fill=(140, 200, 255))
    brow = look.hair if look.hair_style not in ("none",) else _shade(look.skin, 0.55)
    for s in (-1, 1):
        bx2, by2 = P(hx0 + s * ex, hy0 - head_r * 0.38 - mouth * head_r * 0.05)
        d.line([(bx2 - head_r * 0.17, by2), (bx2 + head_r * 0.17, by2 - s * head_r * 0.02)], fill=brow,
               width=max(2, int(head_r * 0.07)))
    if look.glasses:
        for s in (-1, 1):
            cx, cy = P(hx0 + s * ex, hy0 - head_r * 0.05)
            d.ellipse([cx - head_r * 0.25, cy - head_r * 0.25, cx + head_r * 0.25, cy + head_r * 0.25],
                      outline=(60, 50, 40), width=max(2, int(head_r * 0.05)))
    tx, ty = P(hx0, hy0 - head_r * 0.62)
    if look.tilak == "dot":
        d.ellipse([tx - head_r * 0.05, ty - head_r * 0.05, tx + head_r * 0.05, ty + head_r * 0.05], fill=(215, 35, 30))
    elif look.tilak == "vaishnav":
        d.arc([tx - head_r * 0.12, ty - head_r * 0.25, tx + head_r * 0.12, ty + head_r * 0.12], 0, 180,
              fill=(250, 240, 220), width=max(2, int(head_r * 0.05)))
        d.line([(tx, ty - head_r * 0.12), (tx, ty + head_r * 0.08)], fill=(220, 40, 30), width=max(2, int(head_r * 0.05)))
    elif look.tilak == "shaiva":
        for k in range(3):
            yy = ty - head_r * 0.06 + k * head_r * 0.07
            d.line([(tx - head_r * 0.3, yy), (tx + head_r * 0.3, yy)], fill=(245, 245, 240), width=max(2, int(head_r * 0.04)))
        d.ellipse([tx - head_r * 0.04, ty + head_r * 0.0, tx + head_r * 0.04, ty + head_r * 0.08], fill=(215, 35, 30))
    if not (look.monkey or look.lion):
        nx, ny = P(hx0 + f * head_r * 0.06, hy0 + head_r * 0.22)
        d.arc([nx - head_r * 0.1, ny - head_r * 0.08, nx + head_r * 0.1, ny + head_r * 0.08], 0, 180,
              fill=_shade(look.skin, 0.68), width=max(2, int(head_r * 0.04)))
    mx, my = P(hx0 + (f * head_r * 0.05 if look.monkey else 0), hy0 + head_r * (0.6 if (look.monkey or look.lion) else 0.52))
    if look.beard:
        ell(hx0, hy0 + head_r * 0.62, head_r * 0.55, head_r * 0.35, fill=look.beard)
    if mouth > 0.08:
        mh = head_r * (0.06 + 0.24 * mouth)
        d.ellipse([mx - head_r * 0.2, my - mh * 0.5, mx + head_r * 0.2, my + mh], fill=(120, 30, 40))
        d.ellipse([mx - head_r * 0.12, my + mh * 0.3, mx + head_r * 0.12, my + mh * 0.9], fill=(220, 90, 100))
    elif action == "cry":
        d.arc([mx - head_r * 0.2, my, mx + head_r * 0.2, my + head_r * 0.22], 200, 340, fill=(130, 50, 50),
              width=max(2, int(head_r * 0.06)))
    else:
        d.arc([mx - head_r * 0.22, my - head_r * 0.16, mx + head_r * 0.22, my + head_r * 0.1], 20, 160,
              fill=(130, 50, 50), width=max(2, int(head_r * 0.06)))


# ---------------------------------------------------------------- backgrounds

SKIES = {
    "day": ((110, 180, 238), (214, 236, 250)),
    "dawn": ((120, 150, 220), (252, 196, 150)),
    "dusk": ((44, 36, 92), (242, 142, 92)),
    "night": ((10, 16, 46), (44, 54, 104)),
}
SETTING_NAMES = ["courtyard", "forest", "hermitage", "river", "temple", "village", "kailash", "palace", "kitchen"]


@dataclass
class Setting:
    base: Image.Image
    ground: float
    time: str
    lamps: list = field(default_factory=list)   # (x, y, size)
    stars: list = field(default_factory=list)   # (x, y, r)
    water: tuple | None = None                  # (y0, y1) band with ripples
    birds: bool = False
    clouds: list = field(default_factory=list)  # (x, y, scale)


def _grad(w, h, top, bottom):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / max(h - 1, 1)
        d.line([(0, y), (w, y)], fill=_mix(top, bottom, k))
    return img


def _dark(c, time):
    return _shade(c, {"day": 1.0, "dawn": 0.92, "dusk": 0.78, "night": 0.5}[time])


def _sky(w, h, time, seed=7):
    img = _grad(w, h, *SKIES[time])
    d = SafeDraw(ImageDraw.Draw(img))
    rnd = random.Random(seed)
    stars = []
    if time in ("night", "dusk"):
        stars = [(rnd.random() * w, rnd.random() * h * 0.32, rnd.choice([1.5, 2, 3]) * SS) for _ in range(45)]
        d.ellipse([w * 0.74, h * 0.07, w * 0.81, h * 0.2], fill=(255, 238, 196))
    elif time == "day":
        d.ellipse([w * 0.78, h * 0.06, w * 0.86, h * 0.2], fill=(255, 245, 190))
    elif time == "dawn":
        d.ellipse([w * 0.12, h * 0.3, w * 0.22, h * 0.48], fill=(255, 210, 120))
    clouds = [(rnd.random() * w, h * (0.06 + rnd.random() * 0.16), 0.7 + rnd.random() * 0.6) for _ in range(4)] \
        if time in ("day", "dawn") else []
    return img, d, stars, clouds


def _hills(d, w, h, y, cols, amp=0.05):
    for i, c in enumerate(cols):
        pts = [(x, h * (y + 0.04 * i) - math.sin(x / w * 6 + i * 1.7) * h * amp) for x in range(0, w + 40, 40)]
        d.polygon([(0, h)] + pts + [(w, h)], fill=c)


def _tree(d, x, base, s, time, kind=0):
    d.rectangle([x - s * 0.06, base - s * 0.55, x + s * 0.06, base], fill=_dark((110, 72, 44), time))
    greens = [(60, 130, 60), (80, 150, 70), (50, 115, 55)]
    for k, (dx, dy, r) in enumerate([(-0.2, -0.65, 0.28), (0.2, -0.68, 0.27), (0, -0.85, 0.32), (0, -0.6, 0.3)]):
        d.ellipse([x + dx * s - r * s, base + dy * s - r * s, x + dx * s + r * s, base + dy * s + r * s],
                  fill=_dark(greens[(k + kind) % 3], time))


def _hut(d, x, ground, s, time):
    d.rectangle([x - s * 0.3, ground - s * 0.4, x + s * 0.3, ground], fill=_dark((200, 150, 100), time))
    d.polygon([(x - s * 0.42, ground - s * 0.38), (x + s * 0.42, ground - s * 0.38), (x, ground - s * 0.75)],
              fill=_dark((170, 130, 60), time))
    for k in range(6):
        xx = x - s * 0.36 + k * s * 0.14
        d.line([(xx, ground - s * 0.4), (x, ground - s * 0.74)], fill=_dark((140, 100, 45), time), width=2 * SS)
    d.rectangle([x - s * 0.08, ground - s * 0.25, x + s * 0.08, ground], fill=_dark((70, 45, 30), time))


def _diya(d, x, y, s):
    d.chord([x - s * 1.4, y - s * 0.6, x + s * 1.4, y + s * 0.9], 0, 180, fill=(170, 80, 40))


def build_setting(name: str, w: int, h: int, time: str = "day") -> Setting:
    time = time if time in SKIES else "day"
    img, d, stars, clouds = _sky(w, h, time)
    lamps, water, birds = [], None, time in ("day", "dawn")
    ground = h * 0.86
    if name in ("kitchen", "palace"):  # indoors: no clouds or birds
        clouds, birds, stars = [], False, []
    if name == "courtyard":
        _hills(d, w, h, 0.48, [_dark((70, 60, 110), time), _dark((90, 70, 110), time)])
        d.rectangle([0, h * 0.34, w, ground], fill=_dark((196, 128, 82), time))
        d.rectangle([0, h * 0.34, w, h * 0.37], fill=_dark((150, 90, 60), time))
        for k in range(9):
            cx = w * (0.06 + k * 0.11)
            d.ellipse([cx - w * 0.015, h * 0.45, cx + w * 0.015, h * 0.45 + w * 0.03],
                      outline=_dark((235, 215, 190), time), width=3 * SS)
        d.rounded_rectangle([w * 0.42, h * 0.42, w * 0.58, ground], radius=int(w * 0.06), fill=(70, 40, 30))
        d.rectangle([0, ground, w, h], fill=_dark((150, 100, 60), time))
        tx = w * 0.86
        d.rectangle([tx - w * 0.05, ground - h * 0.16, tx + w * 0.05, ground], fill=_dark((225, 200, 170), time))
        d.rectangle([tx - w * 0.055, ground - h * 0.17, tx + w * 0.055, ground - h * 0.15], fill=(200, 60, 40))
        for k in range(14):
            a = k / 14 * math.pi
            cx, cy = tx + math.cos(a) * w * 0.035, ground - h * 0.2 - math.sin(a) * h * 0.08
            d.ellipse([cx - w * 0.012, cy - h * 0.012, cx + w * 0.012, cy + h * 0.012], fill=_dark((60, 140, 60), time))
        d.rectangle([w * 0.04, ground - h * 0.12, w * 0.3, ground - h * 0.1], fill=(110, 70, 40))
        for lx in (0.05, 0.29):
            d.rectangle([w * lx - 6 * SS, ground - h * 0.12, w * lx + 6 * SS, ground], fill=(100, 60, 35))
        if time in ("dusk", "night"):
            lamps = [(w * 0.78, ground - h * 0.005, h * 0.018), (w * 0.5, ground - h * 0.005, h * 0.018)]
    elif name == "kitchen":
        d.rectangle([0, 0, w, ground], fill=_dark((205, 150, 100), time))
        d.rectangle([w * 0.1, h * 0.12, w * 0.3, h * 0.38], fill=SKIES[time][1])  # window
        d.line([(w * 0.2, h * 0.12), (w * 0.2, h * 0.38)], fill=(120, 80, 50), width=6 * SS)
        d.rectangle([0, ground, w, h], fill=_dark((150, 100, 60), time))
        d.rectangle([w * 0.62, ground - h * 0.18, w * 0.92, ground], fill=_dark((170, 110, 70), time))  # chulha
        d.ellipse([w * 0.7, ground - h * 0.27, w * 0.84, ground - h * 0.17], fill=(80, 80, 85))       # pot
        for k in range(6):
            d.ellipse([w * (0.36 + k * 0.035), h * 0.3, w * (0.39 + k * 0.035), h * 0.36], fill=(190, 150, 60))
        lamps = [(w * 0.77, ground - h * 0.19, h * 0.02)]
    elif name in ("forest", "hermitage"):
        _hills(d, w, h, 0.5, [_dark((90, 140, 100), time), _dark((70, 120, 80), time)])
        d.rectangle([0, ground, w, h], fill=_dark((110, 150, 70), time))
        for k, x in enumerate([0.03, 0.17, 0.9, 0.98, 0.3]):
            _tree(d, w * x, ground, h * (0.75 + 0.1 * (k % 2)), time, k)
        if name == "hermitage":
            _hut(d, w * 0.72, ground, h * 0.5, time)
            water = (ground + h * 0.03, ground + h * 0.1)
            d.ellipse([w * 0.05, water[0], w * 0.45, water[1] + h * 0.03], fill=_dark((90, 160, 200), time))
            for k in range(4):
                lx = w * (0.12 + k * 0.08)
                d.ellipse([lx - w * 0.015, water[0] + h * 0.02, lx + w * 0.015, water[0] + h * 0.045],
                          fill=(240, 140, 170))
        d.polygon([(w * 0.4, h), (w * 0.48, ground), (w * 0.56, ground), (w * 0.7, h)], fill=_dark((180, 150, 100), time))
    elif name == "river":
        _hills(d, w, h, 0.45, [_dark((100, 120, 150), time)])
        water = (h * 0.55, h * 0.75)
        d.rectangle([0, water[0], w, water[1]], fill=_dark((70, 140, 190), time))
        d.rectangle([0, water[1], w, h], fill=_dark((200, 175, 130), time))
        for k in range(5):  # ghat steps
            d.rectangle([0, water[1] + k * h * 0.035, w, water[1] + (k + 1) * h * 0.035],
                        outline=_dark((150, 125, 90), time), width=2 * SS)
        if time in ("dusk", "night", "dawn"):
            lamps = [(w * (0.2 + k * 0.2), water[0] + h * 0.06 + (k % 2) * h * 0.04, h * 0.012) for k in range(4)]
    elif name == "temple":
        _hills(d, w, h, 0.55, [_dark((120, 110, 140), time)])
        d.rectangle([0, ground, w, h], fill=_dark((200, 180, 150), time))
        cx = w * 0.5
        d.rectangle([cx - w * 0.16, h * 0.42, cx + w * 0.16, ground], fill=_dark((235, 205, 160), time))
        d.polygon([(cx - w * 0.13, h * 0.42), (cx + w * 0.13, h * 0.42), (cx + w * 0.06, h * 0.12),
                   (cx, h * 0.06), (cx - w * 0.06, h * 0.12)], fill=_dark((225, 180, 120), time))
        d.polygon([(cx, h * 0.06), (cx + w * 0.03, h * 0.0), (cx, h * 0.02)], fill=(230, 90, 40))  # flag
        d.rounded_rectangle([cx - w * 0.05, h * 0.58, cx + w * 0.05, ground], radius=int(w * 0.04), fill=(80, 45, 30))
        for k in range(4):
            d.rectangle([cx - w * (0.18 + k * 0.02), ground - h * 0.02 * (k + 1), cx + w * (0.18 + k * 0.02),
                         ground - h * 0.02 * k], fill=_dark((220, 200, 170), time))
        lamps = [(cx - w * 0.1, ground - h * 0.08, h * 0.016), (cx + w * 0.1, ground - h * 0.08, h * 0.016)] \
            if time != "day" else []
    elif name == "village":
        _hills(d, w, h, 0.5, [_dark((110, 150, 110), time)])
        d.rectangle([0, ground, w, h], fill=_dark((180, 140, 90), time))
        for k, x in enumerate([0.08, 0.3, 0.62, 0.86]):
            s = h * 0.42
            d.rectangle([w * x - s * 0.35, ground - s * 0.5, w * x + s * 0.35, ground], fill=_dark((215, 170, 120), time))
            d.polygon([(w * x - s * 0.45, ground - s * 0.48), (w * x + s * 0.45, ground - s * 0.48),
                       (w * x, ground - s * 0.85)], fill=_dark((170, 70, 50), time))
            d.rectangle([w * x - s * 0.08, ground - s * 0.28, w * x + s * 0.08, ground], fill=(80, 50, 35))
        _tree(d, w * 0.47, ground, h * 0.6, time)
    elif name == "kailash":
        _hills(d, w, h, 0.5, [_dark((170, 180, 210), time)], amp=0.03)
        d.polygon([(w * 0.2, h * 0.7), (w * 0.5, h * 0.12), (w * 0.8, h * 0.7)], fill=_dark((235, 240, 250), time))
        d.polygon([(w * 0.38, h * 0.36), (w * 0.5, h * 0.12), (w * 0.62, h * 0.36), (w * 0.5, h * 0.3)],
                  fill=(255, 255, 255))
        d.rectangle([0, ground, w, h], fill=_dark((210, 215, 230), time))
        d.ellipse([w * 0.3, ground - h * 0.04, w * 0.7, ground + h * 0.04], fill=_dark((180, 170, 160), time))
        birds = False
    elif name == "palace":
        d.rectangle([0, 0, w, ground], fill=_dark((240, 220, 180), time))
        d.rectangle([0, 0, w, h * 0.2], fill=_dark((200, 150, 80), time))  # carved ceiling band
        for k in range(12):
            d.ellipse([w * (k / 12 + 0.02), h * 0.06, w * (k / 12 + 0.06), h * 0.13], fill=_dark((245, 200, 70), time))
        for k in range(6):
            px = w * (0.08 + k * 0.17)
            d.rectangle([px - w * 0.02, h * 0.28, px + w * 0.02, ground], fill=_dark((225, 190, 130), time))
            d.arc([px, h * 0.22, px + w * 0.17, h * 0.5], 180, 360, fill=_dark((200, 150, 80), time), width=6 * SS)
        d.rectangle([0, ground, w, h], fill=_dark((180, 60, 60), time))
        d.rectangle([w * 0.2, ground + h * 0.02, w * 0.8, h], fill=_dark((150, 40, 50), time))
        lamps = [(w * 0.08, h * 0.6, h * 0.016), (w * 0.92, h * 0.6, h * 0.016)] if time != "day" else []
    else:
        d.rectangle([0, ground, w, h], fill=_dark((150, 120, 80), time))
    for lx, ly, s in lamps:
        _diya(d, lx, ly, s)
    return Setting(img, ground, time, lamps, stars, water, birds, clouds)


def draw_live(d, st: Setting, t: float, w: int, h: int):
    for i, (x, y, r) in enumerate(st.stars):
        if math.sin(t * 2 + i) > -0.6:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 220))
    for i, (cx, cy, s) in enumerate(st.clouds):
        x = (cx + t * w * 0.006 * s) % (w * 1.2) - w * 0.1
        for dx, dy, r in ((0, 0, 0.05), (0.04, -0.015, 0.045), (-0.04, -0.008, 0.04), (0.075, 0.005, 0.035)):
            rr = r * w * s * 0.6
            d.ellipse([x + dx * w * s - rr, cy + dy * w * s - rr * 0.6, x + dx * w * s + rr, cy + dy * w * s + rr * 0.6],
                      fill=(255, 255, 255))
    if st.birds:
        for i in range(3):
            bx = (t * w * 0.05 + i * w * 0.13) % (w * 1.3) - w * 0.15
            by = h * (0.18 + 0.05 * i) + math.sin(t * 2 + i) * h * 0.01
            flap = math.sin(t * 12 + i) * h * 0.008
            s = h * 0.012
            d.line([(bx - s, by - flap), (bx, by), (bx + s, by - flap)], fill=(50, 50, 60), width=2 * SS)
    if st.water:
        y0, y1 = st.water
        for k in range(10):
            yy = y0 + (y1 - y0) * (k + 0.5) / 10
            xx = (k * w * 0.37 + t * w * 0.03 * (1 if k % 2 else -1)) % w
            d.line([(xx, yy), (xx + w * 0.05, yy)], fill=(225, 240, 255), width=2 * SS)
    for i, (lx, ly, s) in enumerate(st.lamps):
        fl = 1 + 0.18 * math.sin(t * 13 + i * 2) + 0.08 * math.sin(t * 29 + i)
        d.ellipse([lx - s * 1.3, ly - s * 2.9 * fl, lx + s * 1.3, ly + s * 0.2], fill=(255, 200, 80))
        d.ellipse([lx - s * 0.6, ly - s * 2.0 * fl, lx + s * 0.6, ly], fill=(255, 245, 200))


# ---------------------------------------------------------------- render

def frame_at(st: Setting, base_blur: Image.Image, actors: list[dict], speaker: str | None, t: float, mouth_v: float,
             w: int, h: int, zoom: float, fade: float = 1.0) -> Image.Image:
    W, Hs = base_blur.size
    img = base_blur.copy()
    d = SafeDraw(ImageDraw.Draw(img))
    draw_live(d, st, t, W, Hs)
    unit = Hs * 0.62
    for k, a in enumerate(actors):
        look = CAST.get(a["name"])
        if not look:
            continue
        x = a.get("x", 0.5)
        if a.get("action") == "walk":
            x = a.get("x", 0.2) + (a.get("to_x", x + 0.3) - a.get("x", 0.2)) * min(t / max(a.get("_dur", 6), 0.1), 1)
        m = mouth_v if a["name"] == speaker else 0.0
        draw_character(d, look, x * W, st.ground + a.get("y", 0) * Hs, unit * a.get("scale", 1.0), t, m,
                       a.get("facing", 1), seed=k * 7 + 3, action=a.get("action", "idle"))
    cw, ch = W / zoom, Hs / zoom
    x0, y0 = (W - cw) / 2, (Hs - ch) * 0.6
    out = img.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
    if fade < 1.0:
        out = Image.blend(Image.new("RGB", out.size), out, max(fade, 0.0))
    return out


def render_scene(out_path: str, audio_path: str, w: int, h: int, fps: int, setting: str, actors: list[dict],
                 speaker: str | None, duration: float, time: str = "day", zoom: tuple = (1.0, 1.06),
                 fade_s: float = 0.3):
    """actors: [{"name": "Dadi", "x": 0.3, "facing": 1, "action": "talk"}], x as a fraction of width."""
    st = build_setting(setting, w * SS, h * SS, time)
    blur = st.base.filter(ImageFilter.GaussianBlur(1.5 * SS))
    mouth = loudness(audio_path, fps)
    frames = int(duration * fps)
    actors = [dict(a, _dur=duration) for a in actors]
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
         "-i", "-", "-i", str(audio_path), "-af", "apad", "-t", f"{duration:.3f}", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "44100", "-ac", "2",
         str(out_path)], stdin=subprocess.PIPE)
    try:
        for n in range(frames):
            t = n / fps
            z = zoom[0] + (zoom[1] - zoom[0]) * (n / max(frames - 1, 1))
            fade = min(1.0, t / fade_s, (duration - t) / fade_s) if fade_s else 1.0
            m = mouth[n] if n < len(mouth) else 0.0
            proc.stdin.write(frame_at(st, blur, actors, speaker, t, m, w, h, z, fade).tobytes())
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed while encoding {out_path}")


def render_job(job: dict) -> str:
    """Top-level so it can run in a worker process (Windows spawns new interpreters)."""
    render_scene(**job)
    return job["out_path"]


def still(path: str, setting: str, actors: list[dict], time: str = "day", w: int = 1280, h: int = 720, t: float = 1.0):
    st = build_setting(setting, w * SS, h * SS, time)
    blur = st.base.filter(ImageFilter.GaussianBlur(1.5 * SS))
    frame_at(st, blur, [dict(a, _dur=6) for a in actors], None, t, 0.0, w, h, 1.04).save(path)


def default_layout(names: list[str]) -> list[dict]:
    """Spread actors across the frame, facing the middle."""
    n = len(names)
    out = []
    for i, name in enumerate(names):
        x = 0.5 if n == 1 else 0.28 + 0.44 * i / (n - 1)
        out.append({"name": name, "x": x, "facing": 1 if x <= 0.5 else -1, "action": "idle"})
    return out


__all__ = ["CAST", "ACTIONS", "SETTING_NAMES", "SKIES", "Look", "render_scene", "render_job", "still",
           "default_layout", "build_setting", "draw_character", "loudness", "replace"]
