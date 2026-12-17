"""Stage 7: title options, description with chapters, tags, thumbnail."""
from ..providers.llm import get_llm

SYSTEM = (
    "You write YouTube metadata for a faceless channel about: {niche}. Titles must be honest (no clickbait "
    "the video cannot deliver). Reply with JSON only: "
    '{{"titles": [3 strings under 70 chars], "description": str (2-3 sentences, no links), '
    '"tags": [up to 12 strings], "thumb_text": str (max 4 words)}}.'
)


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def run(run, cfg):
    scenes, timings, idea = run.load("script.json"), run.load("timings.json"), run.load("idea.json")
    mock = {"titles": [idea["title"][:69]], "description": idea.get("angle", ""),
            "tags": ["ai tools", "productivity"], "thumb_text": "HONEST RESULTS"}
    meta = get_llm(cfg).complete(
        SYSTEM.format(niche=cfg["channel"]["niche"]),
        f"Idea: {idea}\nScript headings: {[s['heading'] for s in scenes]}", mock=mock,
    )
    chapters = "\n".join(f"{mmss(t['start'])} {s['heading']}" for s, t in zip(scenes, timings))
    meta["title"] = meta["titles"][0]
    meta["description_full"] = f"{meta['description']}\n\nChapters:\n{chapters}\n"
    run.save("metadata.json", meta)

    from PIL import Image, ImageDraw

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
