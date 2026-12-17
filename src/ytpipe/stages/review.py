"""Stage 3 (human gate): you read the script and drop in the screen demos it asks for."""
from ..state import NeedsInput


def demo_path(run, scene_id: int):
    return run.p("inputs", "demo", f"scene_{scene_id:02d}.mp4")


def run(run, cfg):
    scenes = run.load("script.json")
    wanted = [s for s in scenes if s.get("demo_needed")]
    brief = ["# Demo brief - record these, save as the given filenames\n"]
    for s in wanted:
        brief.append(f"- **{demo_path(run, s['id']).name}** ({s['heading']}): {s['demo_brief']}")
    run.p("demo_brief.md").write_text("\n".join(brief) + "\n", encoding="utf-8")

    if cfg["review"]["require_demo"]:
        missing = [s for s in wanted if not demo_path(run, s["id"]).exists()]
        if missing:
            names = ", ".join(demo_path(run, s["id"]).name for s in missing)
            raise NeedsInput(f"Record demos ({names}) into {run.p('inputs', 'demo')} - see demo_brief.md. "
                             "Review script.json too, then re-run.")
