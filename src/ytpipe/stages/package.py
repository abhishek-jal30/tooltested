"""Stage 7: title options, description with chapters, tags, thumbnail."""
from pathlib import Path

from ..providers.llm import get_llm

SYSTEM = (
    "You write YouTube metadata for a faceless channel about: {niche}. Write titles, description and "
    "thumb_text in {language}. Titles must be honest (no clickbait the video cannot deliver). Reply with JSON "
    'only: {{"titles": [3 strings under 70 chars], "description": str (2-3 sentences, no links), '
    '"tags": [up to 12 strings], "thumb_text": str (max 4 words)}}.'
)

# Fonts that can draw Devanagari (ffmpeg shapes it with HarfBuzz; Pillow here has no raqm).
INDIC_FONTS = ["C:/Windows/Fonts/Nirmala.ttc", "/System/Library/Fonts/Kohinoor.ttc",
               "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"]


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def _ff_path(p: str) -> str:
    return p.replace("\\", "/").replace(":", "\\:")


def story_thumbnail(run, meta, scenes):
    """Scene illustration (one with recurring characters if possible) + big outlined title text."""
    from ..media import ffmpeg

    pick = next((s for s in scenes if s.get("characters")), scenes[0])
    src = run.p("frames", f"scene_{pick['id']:02d}.png")
    font = next((f for f in INDIC_FONTS if Path(f).exists()), None)
    if not font:
        raise SystemExit("No Devanagari-capable font found for the thumbnail (Windows: Nirmala UI).")
    run.p("thumb_text.txt").write_text(meta["thumb_text"], encoding="utf-8")
    draw = (f"drawtext=fontfile='{_ff_path(font)}':textfile=thumb_text.txt:fontsize=110:fontcolor=#FFD21F:"
            "borderw=10:bordercolor=black:x=(w-text_w)/2:y=h-text_h-70")
    ffmpeg("-i", str(src.relative_to(run.root)), "-vf",
           f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,{draw}",
           "-frames:v", "1", "thumbnail.png", cwd=run.root)


def run(run, cfg):
    scenes, timings, idea = run.load("script.json"), run.load("timings.json"), run.load("idea.json")
    mock = {"titles": [idea["title"][:69]], "description": idea.get("angle", ""),
            "tags": ["ai tools", "productivity"], "thumb_text": "HONEST RESULTS"}
    meta = get_llm(cfg).complete(
        SYSTEM.format(niche=cfg["channel"]["niche"], language=cfg["channel"].get("language_name", "English")),
        f"Idea: {idea}\nScript headings: {[s['heading'] for s in scenes]}", mock=mock,
    )
    chapters = "\n".join(f"{mmss(t['start'])} {s['heading']}" for s, t in zip(scenes, timings))
    meta["title"] = meta["titles"][0]
    meta["description_full"] = f"{meta['description']}\n\nChapters:\n{chapters}\n"
    run.save("metadata.json", meta)

    if cfg.get("format", {}).get("kind") in ("story", "animated"):
        return story_thumbnail(run, meta, scenes)

    from PIL import ImageDraw

    from .draw import font, gradient, wrap

    w, h = 1280, 720
    img = gradient(w, h, (10, 10, 20), (70, 20, 90))
    d = ImageDraw.Draw(img)
    f = font(150)
    y = 120
    for line in wrap(d, meta["thumb_text"].upper(), f, w - 160):
        d.text((80, y), line, font=f, fill=(255, 230, 0), stroke_width=6, stroke_fill=(0, 0, 0))
        y += 170
    img.save(run.p("thumbnail.png"))
