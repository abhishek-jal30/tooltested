import argparse
import json
from datetime import date
from pathlib import Path

from .config import batches_dir, load_config, runs_dir
from .pipeline import STAGES, run_pipeline
from .state import Run


def _run(name: str | None, runs: Path) -> Run:
    if not name:
        return Run.latest(runs)
    p = Path(name)
    return Run(p if p.exists() else runs / name)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ytpipe", description="Semi-automated faceless YouTube pipeline")
    ap.add_argument("--channel", "-c", help="channel config: config/channels/<name>.toml (default: config/channel.toml)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="create a run folder for one video")
    n.add_argument("slug")
    r = sub.add_parser("run", help="run stages; stops at human gates")
    r.add_argument("run", nargs="?", help="run folder name (default: latest)")
    r.add_argument("--from", dest="start", choices=STAGES, help="redo from this stage")
    r.add_argument("--until", choices=STAGES)
    r.add_argument("--force", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("run", nargs="?")
    a = sub.add_parser("approve", help="approve final.mp4 for upload")
    a.add_argument("run", nargs="?")
    b = sub.add_parser("batch", help="make several videos in one session and schedule releases")
    bs = b.add_subparsers(dest="bcmd", required=True)
    bn = bs.add_parser("new", help="create N runs")
    bn.add_argument("name")
    bn.add_argument("-n", "--count", type=int, default=3)
    br = bs.add_parser("run", help="advance every run (shared research, then each until it needs you)")
    br.add_argument("name")
    br.add_argument("--until", choices=STAGES)
    bs.add_parser("status").add_argument("name")
    bsch = bs.add_parser("schedule", help="assign release slots to APPROVED runs")
    bsch.add_argument("name")
    bsch.add_argument("--days", default="mon,wed,fri", help="release weekdays, e.g. mon,wed,fri")
    bsch.add_argument("--hour", type=int, help="UTC hour (default: upload.publish_at_utc_hour)")
    bsch.add_argument("--start", help="first possible date, YYYY-MM-DD (default: today)")
    args = ap.parse_args(argv)
    cfg = load_config(channel=args.channel)
    runs = runs_dir(cfg)
    print(f"[channel] {cfg['_channel']} ({cfg['channel']['name']})", flush=True)

    if args.cmd == "batch":
        from . import batch as bt

        kw = dict(runs_dir=runs, batches_dir=batches_dir(cfg))
        if args.bcmd == "new":
            made = bt.new_batch(args.name, args.count, **kw)
            print(f"Created batch '{args.name}' with {len(made)} runs:")
            for r in made:
                print(f"  {r.root}")
            print(f"Next: ytpipe batch run {args.name}")
        elif args.bcmd == "run":
            bt.run_batch(args.name, cfg, until=args.until, **kw)
        elif args.bcmd == "status":
            print(bt.status_table(bt.load_runs(args.name, **kw)))
        elif args.bcmd == "schedule":
            hour = args.hour if args.hour is not None else cfg["upload"].get("publish_at_utc_hour") or 14
            start = date.fromisoformat(args.start) if args.start else date.today()
            done = bt.schedule_batch(args.name, bt.parse_days(args.days), hour, start, **kw)
            for name, when in done:
                print(f"{name} -> {when}")
            if not done:
                print("Nothing to schedule: approve videos first (ytpipe approve <run>).")
        return

    if args.cmd == "new":
        run = Run.create(runs, args.slug)
        print(f"Created {run.root}\nNext: ytpipe run {run.root.name}")
        return
    run = _run(args.run, runs)
    if args.cmd == "run":
        run_pipeline(run, cfg, start=args.start, until=args.until, force=args.force)
    elif args.cmd == "status":
        print(json.dumps(run.status(), indent=2))
    elif args.cmd == "approve":
        if not run.p("final.mp4").exists():
            raise SystemExit("No final.mp4 yet - nothing to approve.")
        run.p("approved.flag").write_text("approved\n")
        print("Approved. Run: ytpipe run to upload.")


if __name__ == "__main__":
    main()
