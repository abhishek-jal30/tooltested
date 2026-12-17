"""Stage 2: write the script from the chosen idea AND the creator's own notes.

The notes gate is deliberate: it is what keeps each video original rather than templated.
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


def read_notes(run) -> str:
    text = run.p("inputs", "notes.md").read_text(encoding="utf-8-sig")  # -sig: tolerate a Notepad BOM
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")).strip()


def run(run, cfg):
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
    scenes = get_llm(cfg).complete(
        SYSTEM.format(niche=cfg["channel"]["niche"], countries=", ".join(cfg["channel"]["target_countries"]), words=words),
        f"Idea: {idea}\n\nCreator's notes (the only source of opinions/results):\n{notes}",
        mock=mock, max_tokens=8000,
    )
    for s in scenes:
        s["narration"] = re.sub(r"\s+", " ", s["narration"]).strip()
    run.save("script.json", scenes)
