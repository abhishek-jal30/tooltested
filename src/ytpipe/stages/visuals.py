"""Stage 5: title/bullet slides for every scene (shown when there is no screen demo).

on_screen items are bullets, except items that contain line breaks: those are code or config snippets.
Consecutive snippets are merged into one monospace panel with their line breaks kept.
"""
from PIL import Image, ImageDraw

from .draw import font, gradient, mono_font, wrap

TEXT, BULLET, CODE, PANEL = (255, 255, 255), (190, 200, 255), (225, 230, 255), (12, 14, 28)


def layout_items(items: list[str]) -> list[tuple[str, object]]:
    """[("bullet", text) | ("code", [lines])]; consecutive multi-line items share one code panel."""
    out: list[tuple[str, object]] = []
    for item in items:
        if "\n" in item:
            lines = item.strip("\n").split("\n")
            if out and out[-1][0] == "code":
                out[-1][1].extend(lines)
            else:
                out.append(("code", lines))
        else:
            out.append(("bullet", item))
    return out


def render_scene(scene: dict, w: int, h: int, bg=None) -> tuple[Image.Image, int]:
    """Returns the slide and the lowest y any text reached (for overflow checks)."""
    img = (bg or gradient(w, h)).copy()
    d = ImageDraw.Draw(img)
    head_f, body_f = font(int(h * 0.075)), font(int(h * 0.048))
    x, y = int(w * 0.08), int(h * 0.16)
    for line in wrap(d, scene["heading"], head_f, int(w * 0.8)):
        d.text((x, y), line, font=head_f, fill=TEXT)
        y += int(h * 0.09)
    y += int(h * 0.04)
    blocks = layout_items(scene.get("on_screen", []))

    # Size code so every block fits on the slide: shrink the monospace font if needed.
    code_lines = sum(len(b[1]) for b in blocks if b[0] == "code")
    bullets = [b for b in blocks if b[0] == "bullet"]
    bullet_h = sum(len(wrap(d, t, body_f, int(w * 0.78))) * int(h * 0.065) + int(h * 0.02) for _, t in bullets)
    panels = sum(1 for b in blocks if b[0] == "code")
    room = h * 0.95 - y - bullet_h - panels * int(h * 0.05)
    size = int(h * 0.034)
    if code_lines:
        size = max(14, min(size, int(room / (code_lines * 1.35))))
    code_f, code_lh, pad = mono_font(size), int(size * 1.35), int(size * 0.8)

    def bullet_height(text):
        return len(wrap(d, text, body_f, int(w * 0.78))) * int(h * 0.065) + int(h * 0.02)

    for n, (kind, value) in enumerate(blocks):
        if kind == "bullet":
            for i, line in enumerate(wrap(d, value, body_f, int(w * 0.78))):
                d.text((x, y), ("•  " if i == 0 else "    ") + line, font=body_f, fill=BULLET)
                y += int(h * 0.065)
            y += int(h * 0.02)
        else:
            rows = []
            for line in value:  # keep breaks; wrap only lines wider than the panel
                rows += wrap(d, line, code_f, int(w * 0.80) - 2 * pad) if line.strip() else [""]
            # Too long even at the smallest readable size: trim and say so, rather than overflow.
            later = sum(bullet_height(t) for k, t in blocks[n + 1:] if k == "bullet")
            fit = int((h * 0.95 - y - later - 2 * pad) // code_lh)
            if len(rows) > max(fit, 2):
                rows = rows[:max(fit, 2) - 1] + ["…"]
            top, bottom = y, y + 2 * pad + len(rows) * code_lh
            d.rounded_rectangle((x, top, int(w * 0.92), bottom), radius=int(size * 0.6), fill=PANEL,
                                outline=(70, 80, 140), width=2)
            ty = top + pad
            for row in rows:
                d.text((x + pad, ty), row, font=code_f, fill=CODE)
                ty += code_lh
            y = bottom + int(h * 0.03)
    return img, y


def run_story(run, cfg):
    """One illustration per scene. Existing images are kept, so a re-run only fills in what is missing."""
    from ..providers.images import build_prompt, get_images

    w, h = cfg["video"]["width"], cfg["video"]["height"]
    gen, kind = get_images(cfg), cfg["providers"].get("images", "mock")
    made = run.load("image_prompts.json") if run.p("image_prompts.json").exists() else {}
    if made.get("provider") != kind:
        made = {"provider": kind, "prompts": {}}  # switching generator: redo every image
    for s in run.load("script.json"):
        out, prompt = run.p("frames", f"scene_{s['id']:02d}.png"), build_prompt(s, cfg)
        if not out.exists() or made["prompts"].get(str(s["id"])) != prompt:
            gen.generate(prompt, out, w, h, seed=s["id"])
            made["prompts"][str(s["id"])] = prompt
            run.save("image_prompts.json", made)  # after each image: an interrupted run resumes, not restarts
    run.save("image_prompts.json", made)


def animation_jobs(run, cfg) -> list[dict]:
    v = cfg["video"]
    jobs = []
    for s, t in zip(run.load("script.json"), run.load("timings.json")):
        z = (1.0, 1.06) if s["id"] % 2 else (1.06, 1.0)  # alternate push-in / pull-out
        jobs.append(dict(out_path=str(run.p("clips", f"scene_{s['id']:02d}.mp4")),
                         audio_path=str(run.root / t["audio"]), w=v["width"], h=v["height"], fps=v["fps"],
                         setting=s["setting"], actors=s["actors"], speaker=s.get("speaker"),
                         duration=t["duration"], time=s["time"], zoom=z))
    return jobs


def run_animated(run, cfg):
    """Render every scene as an animated clip (with its narration), several scenes at once."""
    import os
    from concurrent.futures import ProcessPoolExecutor

    from ..anim import render_job, still

    jobs = animation_jobs(run, cfg)
    run.p("clips").mkdir(parents=True, exist_ok=True)
    for s in run.load("script.json"):  # stills: thumbnail source and a quick visual check
        still(str(run.p("frames", f"scene_{s['id']:02d}.png")), s["setting"], s["actors"], s["time"])
    workers = max(1, min(len(jobs), (os.cpu_count() or 2) - 2, cfg["video"].get("render_workers", 8)))
    print(f"[visuals] animating {len(jobs)} scenes on {workers} processes", flush=True)
    if workers == 1:
        for j in jobs:
            render_job(j)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for done in pool.map(render_job, jobs):
            print(f"[visuals]   {done.rsplit(os.sep, 1)[-1]}", flush=True)


def run(run, cfg):
    kind = cfg.get("format", {}).get("kind")
    if kind == "animated":
        return run_animated(run, cfg)
    if kind == "story":
        return run_story(run, cfg)
    w, h = cfg["video"]["width"], cfg["video"]["height"]
    bg = gradient(w, h)
    for s in run.load("script.json"):
        img, _ = render_scene(s, w, h, bg)
        img.save(run.p("frames", f"scene_{s['id']:02d}.png"))
