"""Scene illustrations for the story format. `mock` draws free placeholders; real generators plug in here."""
from pathlib import Path


def build_prompt(scene: dict, cfg: dict) -> str:
    """Same style + the same character descriptions in every prompt keeps the cast recognisable."""
    st = cfg.get("story", {})
    chars = st.get("characters", {})
    cast = "; ".join(f"{n}: {chars[n]}" for n in scene.get("characters", []) if n in chars)
    parts = [scene["image_prompt"], f"Characters: {cast}" if cast else "", st.get("reverence", ""),
             f"Style: {st.get('style', '')}", "Wide 16:9 composition."]
    return " ".join(p for p in parts if p)


class MockImages:
    """Placeholder art: a gradient card with the English scene prompt, so the full video can be checked for free."""

    def generate(self, prompt: str, out: Path, w: int, h: int, seed: int = 0):
        from PIL import ImageDraw

        from ..stages.draw import font, gradient, wrap

        palettes = [((60, 20, 10), (200, 110, 20)), ((10, 20, 60), (40, 90, 170)), ((40, 10, 40), (150, 40, 90))]
        top, bottom = palettes[seed % len(palettes)]
        img = gradient(w, h, top, bottom)
        d = ImageDraw.Draw(img)
        d.text((80, 60), "PLACEHOLDER ART", font=font(48), fill=(255, 220, 120))
        y = 160
        for line in wrap(d, prompt.split(" Characters:")[0], font(54), w - 160)[:12]:
            d.text((80, y), line, font=font(54), fill=(255, 255, 255))
            y += 70
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out)


def get_images(cfg: dict):
    kind = cfg["providers"].get("images", "mock")
    if kind == "mock":
        return MockImages()
    raise SystemExit(f"Unknown providers.images = '{kind}'. Available: mock")
