import importlib

from .state import NeedsInput

STAGES = ["research", "script", "review", "voice", "visuals", "edit", "package", "upload", "analytics"]


def run_pipeline(run, cfg, start: str | None = None, until: str | None = None, force: bool = False) -> bool:
    """Runs stages in order. Returns True if it reached the end, False if it stopped for human input."""
    if start:
        run.reset_from(STAGES[STAGES.index(start):])
    for name in STAGES:
        if run.is_done(name) and not force:
            if name == until:
                return True
            continue
        print(f"[{name}] ...", flush=True)
        stage = importlib.import_module(f"ytpipe.stages.{name}")  # lazy: heavy deps only load when needed
        try:
            stage.run(run, cfg)
        except NeedsInput as e:
            run.mark_waiting(name, str(e))
            print(f"[{name}] WAITING FOR YOU: {e}")
            return False
        run.mark_done(name)
        print(f"[{name}] done")
        if name == until:
            return True
    return True
