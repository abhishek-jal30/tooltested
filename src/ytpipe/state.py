"""A Run is a folder holding every artifact of one video plus its stage status."""
import json
import re
from datetime import date
from pathlib import Path


class NeedsInput(Exception):
    """Raised by a stage that must wait for the human (not an error)."""


NOTES_TEMPLATE = """# Your notes for this video (REQUIRED - this is what makes the video original)
# Write: your opinion, what you actually tested, numbers/results, what surprised you,
# mistakes to avoid. 150+ words (review.min_notes_words). Lines starting with '#' are ignored.

"""


class Run:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @classmethod
    def create(cls, base: Path, slug: str) -> "Run":
        slug = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-") or "video"
        run = cls(Path(base) / f"{date.today().isoformat()}-{slug}")
        (run.root / "inputs" / "demo").mkdir(parents=True, exist_ok=True)
        notes = run.root / "inputs" / "notes.md"
        if not notes.exists():
            notes.write_text(NOTES_TEMPLATE, encoding="utf-8")
        return run

    @classmethod
    def latest(cls, base: Path) -> "Run":
        runs = sorted(p for p in Path(base).iterdir() if p.is_dir()) if Path(base).exists() else []
        if not runs:
            raise SystemExit("No runs yet. Create one with: ytpipe new <slug>")
        return cls(runs[-1])

    def p(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def save(self, name: str, obj) -> None:
        self.p(name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")

    def load(self, name: str):
        return json.loads(self.p(name).read_text(encoding="utf-8"))

    # --- stage status -------------------------------------------------
    def _status(self) -> dict:
        f = self.root / "status.json"
        return json.loads(f.read_text()) if f.exists() else {"done": [], "waiting": None}

    def _write_status(self, s: dict) -> None:
        (self.root / "status.json").write_text(json.dumps(s, indent=2))

    def is_done(self, stage: str) -> bool:
        return stage in self._status()["done"]

    def mark_done(self, stage: str) -> None:
        s = self._status()
        if stage not in s["done"]:
            s["done"].append(stage)
        s["waiting"] = None
        self._write_status(s)

    def mark_waiting(self, stage: str, why: str) -> None:
        s = self._status()
        s["waiting"] = {"stage": stage, "why": why}
        self._write_status(s)

    def reset_from(self, stages: list[str]) -> None:
        s = self._status()
        s["done"] = [d for d in s["done"] if d not in stages]
        self._write_status(s)

    def status(self) -> dict:
        return self._status()
