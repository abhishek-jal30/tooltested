"""Stage 2: write the script from the chosen idea AND the creator's own notes.

The notes gate (review.require_notes) keeps each video original rather than templated. With the gate
off and no notes, the script is a general explainer that makes no first-person or invented claims.
"""
import re

from ..providers.llm import get_llm
from ..state import NeedsInput

SYSTEM = (
    "You write scripts for a faceless YouTube channel about: {niche}. Audience: working professionals in "
    "{countries}. Rules: use ONLY the creator's notes as the source of opinions and results; never invent "
    "benchmarks, numbers or tests; no filler, no 'in today's video' padding; strong hook in first 15s; "
    "about {words} words total. Scenes where the creator must record a screen demo get demo_needed=true "
    "plus a precise demo_brief. Reply with JSON only: "
    '[{{"id": int, "heading": str, "narration": str, "on_screen": [str], "demo_needed": bool, "demo_brief": str}}].'
)

# Used when require_notes is off and the creator gave no (or too few) notes.
SYSTEM_NO_NOTES = (
    "You write scripts for a faceless YouTube channel about: {niche}. Audience: working professionals in "
    "{countries}. There are NO creator notes: this is a general explainer, not a test or review. Rules: never "
    "write in the first person about personal experience ('I tested', 'in my workflow', 'when I tried'); never "
    "invent benchmarks, statistics, percentages, prices, release dates or quotes; if a fact may be out of date "
    "or you are unsure of it, leave it out or say it varies; explain concepts, trade-offs and practical steps "
    "instead. No filler, no 'in today's video' padding; strong hook in first 15s; about {words} words total. "
    "on_screen holds short bullet text and may include tiny code or config snippets. Every scene has "
    "demo_needed=false and demo_brief=\"\". Reply with JSON only: "
    '[{{"id": int, "heading": str, "narration": str, "on_screen": [str], "demo_needed": bool, "demo_brief": str}}].'
)


# Story format (e.g. the bhakti channel): narrated, illustrated scenes.
SYSTEM_STORY = (
    "You write episodes for a faceless YouTube channel: {niche}. Write the narration in {language}, in warm, "
    "simple spoken style a family enjoys listening to (like a grandmother telling a story), about {words} words "
    "in total, split into {scenes} scenes. Rules: follow the well-known traditional version of the story and do "
    "not invent new events about deities or saints; do not quote shlokas, chaupais or verses unless you are "
    "certain of the exact words (otherwise paraphrase); no fear, threats or curses aimed at the viewer; no "
    "claims of miracles happening to viewers; no politics or comparison of religions. {frame} {reverence} "
    "Open with a hook in the first 15 seconds and end with the story's bhakti lesson and a gentle line inviting "
    "viewers to watch the next episode. Recurring characters: {cast}. "
    "For each scene, image_prompt is ONE English sentence describing a single illustration (who, doing what, "
    "where, mood, camera angle); it must not ask for any text in the image. characters lists which recurring "
    "characters (by exact name) appear in that image. Reply with JSON only: "
    '[{{"id": int, "heading": str ({language}, 2-5 words), "narration": str, "image_prompt": str, '
    '"characters": [str]}}].'
)


def story_scenes(run, cfg, idea) -> list[dict]:
    v, st = cfg["video"], cfg.get("story", {})
    words = int(v["target_minutes"] * v.get("words_per_minute", 150))
    chars = st.get("characters", {})
    system = SYSTEM_STORY.format(
        niche=cfg["channel"]["niche"], language=cfg["channel"].get("language_name", "English"), words=words,
        scenes=max(8, round(v["target_minutes"] * 3)), frame=st.get("frame", ""), reverence=st.get("reverence", ""),
        cast="; ".join(f"{k} ({d})" for k, d in chars.items()) or "none")
    names = list(chars)[:2]
    mock = [{"id": i, "heading": f"दृश्य {i}", "narration": f"यह कहानी का दृश्य {i} है। {idea['title']}",
             "image_prompt": f"Scene {i} of the story: {idea['title']}", "characters": names if i in (1, 4) else []}
            for i in range(1, 5)]
    scenes = get_llm(cfg).complete(system, f"Episode idea: {idea}", mock=mock, max_tokens=12000)
    for s in scenes:
        s["narration"] = re.sub(r"\s+", " ", s["narration"]).strip()
        s.setdefault("on_screen", [])
        s["characters"] = [c for c in s.get("characters", []) if c in chars]
        s["demo_needed"], s["demo_brief"] = False, ""
    return scenes


# Animated format: the same storytelling, plus stage directions the 2D animator can draw.
DIRECTIONS = (
    " This episode is ANIMATED with a fixed cast and fixed sets. For every scene also give stage directions: "
    "setting (one of {settings}), time (one of {times}), actors (0-3 people on screen, each "
    '{{"name": one of {names}, "action": one of {actions}, "x": 0.15-0.85 left-to-right position, '
    '"facing": 1 for right or -1 for left}}), and speaker (the on-screen name whose mouth should move with the '
    "narration, usually Dadi in the frame scenes, or null). Characters face whoever they talk to. Use 'walk' "
    "with an extra \"to_x\" for arrivals. Use only names from the list; if a story figure is not in the list, "
    "keep them off screen and tell their part in the narration. Reply with JSON only: "
    '[{{"id": int, "heading": str, "narration": str, "setting": str, "time": str, "speaker": str|null, '
    '"actors": [{{"name": str, "action": str, "x": float, "facing": int}}]}}].'
)


def clean_directions(scene: dict) -> dict:
    """Keep only what the animator can draw; anything unknown falls back to something safe."""
    from ..anim import ACTIONS, CAST, SETTING_NAMES, SKIES

    scene["setting"] = scene.get("setting") if scene.get("setting") in SETTING_NAMES else "forest"
    scene["time"] = scene.get("time") if scene.get("time") in SKIES else "day"
    actors = []
    for a in scene.get("actors") or []:
        if not isinstance(a, dict) or a.get("name") not in CAST or len(actors) == 3:
            continue
        x = min(max(float(a.get("x", 0.5)), 0.12), 0.88)
        act = {"name": a["name"], "action": a.get("action") if a.get("action") in ACTIONS else "idle",
               "x": x, "facing": 1 if float(a.get("facing", 1 if x <= 0.5 else -1)) >= 0 else -1}
        if act["action"] == "walk":
            act["to_x"] = min(max(float(a.get("to_x", x + 0.25)), 0.1), 0.9)
        actors.append(act)
    if len(actors) >= 2:  # people in a scene stand close and face each other
        actors.sort(key=lambda a: a["x"])
        span = 0.26 if len(actors) == 2 else 0.4
        for i, a in enumerate(actors):
            new_x = 0.5 - span / 2 + span * i / (len(actors) - 1)
            if a["action"] == "walk":
                a["to_x"] = new_x
            else:
                a["x"] = new_x
            a["facing"] = 1 if i < len(actors) / 2 else -1
    scene["actors"] = actors
    names = [a["name"] for a in actors]
    if scene.get("speaker") not in names:
        scene["speaker"] = "Dadi" if "Dadi" in names else None
    scene["characters"] = names
    return scene


def animated_scenes(run, cfg, idea) -> list[dict]:
    from ..anim import ACTIONS, CAST, SETTING_NAMES, SKIES

    v, st = cfg["video"], cfg.get("story", {})
    words = int(v["target_minutes"] * v.get("words_per_minute", 150))
    chars = st.get("characters", {})
    system = SYSTEM_STORY.format(
        niche=cfg["channel"]["niche"], language=cfg["channel"].get("language_name", "English"), words=words,
        scenes=max(8, round(v["target_minutes"] * 3)), frame=st.get("frame", ""), reverence=st.get("reverence", ""),
        cast="; ".join(f"{k} ({d})" for k, d in chars.items()) or "none")
    system = system.split(" For each scene, image_prompt")[0] + DIRECTIONS.format(
        settings=SETTING_NAMES, times=list(SKIES), names=list(CAST), actions=ACTIONS)
    mock = [{"id": i, "heading": f"दृश्य {i}", "narration": f"यह कहानी का दृश्य {i} है। {idea['title']}",
             "setting": ["courtyard", "hermitage", "forest", "courtyard"][i - 1],
             "time": ["dusk", "dawn", "day", "night"][i - 1], "speaker": "Dadi" if i in (1, 4) else None,
             "actors": ([{"name": "Dadi", "action": "talk", "x": 0.3, "facing": 1},
                         {"name": "Gopu", "action": "namaste", "x": 0.6, "facing": -1}] if i in (1, 4) else
                        [{"name": "Shabari", "action": "sweep", "x": 0.4, "facing": 1}] if i == 2 else
                        [{"name": "Shri Ram", "action": "walk", "x": 0.2, "to_x": 0.5, "facing": 1}])}
            for i in range(1, 5)]
    scenes = get_llm(cfg).complete(system, f"Episode idea: {idea}", mock=mock, max_tokens=16000)
    for s in scenes:
        s["narration"] = re.sub(r"\s+", " ", s["narration"]).strip()
        s.setdefault("on_screen", [])
        s["demo_needed"], s["demo_brief"] = False, ""
        clean_directions(s)
    return scenes


def read_notes(run) -> str:
    text = run.p("inputs", "notes.md").read_text(encoding="utf-8-sig")  # -sig: tolerate a Notepad BOM
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")).strip()


def run(run, cfg):
    kind = cfg.get("format", {}).get("kind")
    if kind == "story":
        run.save("script.json", story_scenes(run, cfg, run.load("idea.json")))
        return
    if kind == "animated":
        run.save("script.json", animated_scenes(run, cfg, run.load("idea.json")))
        return
    notes = read_notes(run)
    need = cfg["review"].get("min_notes_words", 50)
    have = len(notes.split())
    if cfg["review"]["require_notes"] and have < need:
        raise NeedsInput(f"Write your own notes ({need}+ words, you have {have}; '#' lines don't count) in "
                         f"{run.p('inputs', 'notes.md')}, then re-run.")
    idea = run.load("idea.json")
    words = int(cfg["video"]["target_minutes"] * 150)

    mock = [
        {"id": 1, "heading": "Hook", "narration": f"{idea['title']}. Here is what actually happened.",
         "on_screen": [idea["title"]], "demo_needed": False, "demo_brief": ""},
        {"id": 2, "heading": "The setup", "narration": "First, the exact tasks I gave it and how I measured the result.",
         "on_screen": ["Tasks", "How I measured"], "demo_needed": True,
         "demo_brief": "Screen-record the task list and the timer running."},
        {"id": 3, "heading": "Results", "narration": " ".join(notes.split()[:40]) or "Results go here.",
         "on_screen": ["Results"], "demo_needed": True, "demo_brief": "Screen-record the finished output."},
        {"id": 4, "heading": "Verdict", "narration": "So is it worth it? Here is my honest take and who should skip it.",
         "on_screen": ["Verdict"], "demo_needed": False, "demo_brief": ""},
    ]
    fmt = dict(niche=cfg["channel"]["niche"], countries=", ".join(cfg["channel"]["target_countries"]), words=words)
    if have >= need:
        system, prompt = SYSTEM.format(**fmt), f"Idea: {idea}\n\nCreator's notes (the only source of opinions/results):\n{notes}"
    else:  # notes gate is off and notes are missing: honest general explainer
        print(f"[script] no-notes mode ({have} words of notes): general explainer, no first-person claims", flush=True)
        system, prompt = SYSTEM_NO_NOTES.format(**fmt), f"Idea: {idea}"
        for s in mock:
            s["demo_needed"], s["demo_brief"] = False, ""
    scenes = get_llm(cfg).complete(system, prompt, mock=mock, max_tokens=8000)
    for s in scenes:
        s["narration"] = re.sub(r"\s+", " ", s["narration"]).strip()
    run.save("script.json", scenes)
