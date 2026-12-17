"""Batch mode: produce several videos in one work session, release them across the week.

You still write the notes, record the demos and approve each video. Batch mode only removes the
repetition: it creates N runs, gives each a different idea from ONE shared research pass (so quota is
spent once), shows one status table, and assigns release slots on the weekdays you choose.
"""
import json
from datetime import date, datetime, timedelta, timezone

from .config import ROOT
from .pipeline import run_pipeline
from .state import Run

RUNS = ROOT / "runs"
BATCHES = ROOT / "batches"
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
ISO = "%Y-%m-%dT%H:%M:%S.000Z"


def parse_days(text: str) -> set[int]:
    try:
        days = {WEEKDAYS[d.strip().lower()[:3]] for d in text.split(",") if d.strip()}
    except KeyError as e:
        raise SystemExit(f"Unknown weekday {e}. Use e.g. mon,wed,fri")
    if not days:
        raise SystemExit("Give at least one weekday, e.g. --days mon,wed,fri")
    return days


def new_batch(name: str, count: int, runs_dir=RUNS, batches_dir=BATCHES) -> list[Run]:
    if count < 1:
        raise SystemExit("--count must be at least 1")
    manifest = batches_dir / f"{name}.json"
    if manifest.exists():
        raise SystemExit(f"Batch '{name}' already exists ({manifest}). Pick another name.")
    runs = []
    for i in range(1, count + 1):
        run = Run.create(runs_dir, f"{name}-{i}")
        run.save("meta.json", {"batch": name, "index": i})
        runs.append(run)
    batches_dir.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "name": name, "created": date.today().isoformat(), "runs": [r.root.name for r in runs],
    }, indent=2))
    return runs


def load_runs(name: str, runs_dir=RUNS, batches_dir=BATCHES) -> list[Run]:
    manifest = batches_dir / f"{name}.json"
    if not manifest.exists():
        raise SystemExit(f"No batch named '{name}'. Create it with: ytpipe batch new {name} -n 3")
    return [Run(runs_dir / r) for r in json.loads(manifest.read_text())["runs"]]


def run_batch(name: str, cfg: dict, runs_dir=RUNS, batches_dir=BATCHES, until: str | None = None) -> dict[str, bool]:
    """Advance every run as far as it can go. One run waiting for you never blocks the others."""
    runs = load_runs(name, runs_dir, batches_dir)
    first = runs[0]
    run_pipeline(first, cfg, until="research")  # shared research, quota spent once
    ideas = first.load("research/ideas.json")
    if len(ideas) < len(runs):
        raise SystemExit(f"Research returned {len(ideas)} ideas but the batch has {len(runs)} videos. "
                         "Make the batch smaller or add seed queries in config/channel.toml.")
    for i, run in enumerate(runs):
        if i > 0 and not run.is_done("research"):
            run.save("research/outliers.json", first.load("research/outliers.json"))
            run.save("research/ideas.json", ideas)
            run.save("idea.json", ideas[i])
            run.mark_done("research")
    results = {}
    for run in runs:
        print(f"\n=== {run.root.name} ===")
        results[run.root.name] = run_pipeline(run, cfg, until=until)
    print("\n" + status_table(runs))
    return results


def status_table(runs: list[Run]) -> str:
    rows = [f"{'run':34} {'stage':10} {'approved':9} {'release (UTC)':22} state"]
    for run in runs:
        st = run.status()
        waiting = st["waiting"]
        slot = run.p("publish_at.json")
        release = json.loads(slot.read_text())["publish_at"][:16].replace("T", " ") if slot.exists() else "-"
        uploaded = run.p("upload.json").exists()
        stage = waiting["stage"] if waiting else (st["done"][-1] if st["done"] else "-")
        state = "uploaded" if uploaded else (f"waiting: {waiting['why'][:60]}" if waiting else "in progress")
        approved = "yes" if run.p("approved.flag").exists() else "no"
        rows.append(f"{run.root.name:34} {stage:10} {approved:9} {release:22} {state}")
    return "\n".join(rows)


def slots(days: set[int], hour: int, start: date, taken: set[str], now: datetime | None = None):
    """Yield future release datetimes (UTC) on the chosen weekdays, skipping slots already used."""
    now = now or datetime.now(timezone.utc)
    d = start
    while True:
        dt = datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc)
        if d.weekday() in days and dt > now and dt.strftime(ISO) not in taken:
            yield dt
        d += timedelta(days=1)


def schedule_batch(name: str, days: set[int], hour: int, start: date,
                   runs_dir=RUNS, batches_dir=BATCHES, now: datetime | None = None) -> list[tuple[str, str]]:
    """Give each APPROVED run without a slot the next free slot. Unapproved runs are left alone."""
    runs = load_runs(name, runs_dir, batches_dir)
    taken = {json.loads(f.read_text())["publish_at"] for f in runs_dir.glob("*/publish_at.json")}
    gen = slots(days, hour, start, taken, now)
    assigned = []
    for run in runs:
        if run.p("publish_at.json").exists() or not run.p("approved.flag").exists():
            continue
        when = next(gen).strftime(ISO)
        run.save("publish_at.json", {"publish_at": when})
        assigned.append((run.root.name, when))
    return assigned

