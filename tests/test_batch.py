import copy
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from ytpipe import batch as bt
from offline import offline_config
from ytpipe.pipeline import run_pipeline
from ytpipe.state import Run

NOTES = "I tested three agents on real tickets. " * 25  # 175 words, above min_notes_words


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.tmp.name) / "runs"
        self.batches_dir = Path(self.tmp.name) / "batches"
        self.cfg = offline_config()
        self.cfg["review"]["require_demo"] = False
        self.kw = dict(runs_dir=self.runs_dir, batches_dir=self.batches_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, n=3):
        runs = bt.new_batch("wk1", n, **self.kw)
        for r in runs:
            r.p("inputs", "notes.md").write_text(NOTES)
        return runs

    def fake_render(self, run):
        for s in ("visuals", "edit", "package"):
            run.mark_done(s)
        run.save("metadata.json", {"title": "t", "description_full": "d", "tags": []})

    def test_new_creates_runs_and_rejects_duplicate(self):
        runs = self.make(3)
        self.assertEqual(len(runs), 3)
        self.assertEqual(json.loads(runs[1].p("meta.json").read_text())["batch"], "wk1")
        with self.assertRaises(SystemExit):
            bt.new_batch("wk1", 2, **self.kw)

    def test_each_run_gets_a_different_idea(self):
        runs = self.make(3)
        bt.run_batch("wk1", self.cfg, until="voice", **self.kw)
        titles = [r.load("idea.json")["title"] for r in runs]
        self.assertEqual(len(set(titles)), 3)

    def test_research_is_told_which_topics_were_already_made(self):
        from ytpipe.stages.research import made_topics
        old = Run.create(self.runs_dir, "old-video")
        old.save("idea.json", {"title": "CLAUDE.md vs AGENTS.md — explained"})
        runs = self.make(2)
        runs[0].save("idea.json", {"title": "current run's own idea"})
        self.assertEqual(made_topics(runs[0]), ["CLAUDE.md vs AGENTS.md — explained"])

    def test_too_many_videos_for_ideas_is_rejected(self):
        self.make(5)  # mock research returns 3 ideas
        with self.assertRaises(SystemExit):
            bt.run_batch("wk1", self.cfg, **self.kw)

    def test_one_waiting_run_does_not_block_others(self):
        runs = self.make(2)
        runs[1].p("inputs", "notes.md").write_text("too short")
        res = bt.run_batch("wk1", self.cfg, until="voice", **self.kw)
        self.assertFalse(res[runs[0].root.name] and res[runs[1].root.name])
        self.assertTrue(runs[0].is_done("voice"))
        self.assertEqual(runs[1].status()["waiting"]["stage"], "script")

    def test_schedule_only_approved_and_spreads_weekdays(self):
        runs = self.make(3)
        bt.run_batch("wk1", self.cfg, until="voice", **self.kw)
        for r in runs:
            self.fake_render(r)
        runs[0].p("approved.flag").write_text("a")
        runs[1].p("approved.flag").write_text("a")
        now = datetime(2026, 12, 17, 9, tzinfo=timezone.utc)  # a Thursday
        got = bt.schedule_batch("wk1", bt.parse_days("mon,wed,fri"), 14, date(2026, 12, 17), now=now, **self.kw)
        self.assertEqual([n for n, _ in got], [runs[0].root.name, runs[1].root.name])
        self.assertEqual([w[:10] for _, w in got], ["2026-12-18", "2026-12-21"])  # Fri, Mon
        self.assertFalse(runs[2].p("publish_at.json").exists())
        # approving the third later gets the NEXT free slot, not a duplicate
        runs[2].p("approved.flag").write_text("a")
        more = bt.schedule_batch("wk1", bt.parse_days("mon,wed,fri"), 14, date(2026, 12, 17), now=now, **self.kw)
        self.assertEqual(more[0][1][:10], "2026-12-23")  # Wed

    def test_upload_waits_for_slot_then_uses_it(self):
        runs = self.make(1)
        run = runs[0]
        bt.run_batch("wk1", self.cfg, until="voice", **self.kw)
        self.fake_render(run)
        run.p("approved.flag").write_text("a")
        bt.run_batch("wk1", self.cfg, **self.kw)
        self.assertEqual(run.status()["waiting"]["stage"], "upload")
        self.assertIn("batch schedule", run.status()["waiting"]["why"])
        bt.schedule_batch("wk1", bt.parse_days("mon"), 14, date(2030, 1, 1), **self.kw)
        bt.run_batch("wk1", self.cfg, **self.kw)
        req = run.load("upload.json")["request"]
        self.assertEqual(req["status"]["publishAt"], run.load("publish_at.json")["publish_at"])
        self.assertEqual(req["status"]["privacyStatus"], "private")

    def test_parse_days_rejects_garbage(self):
        with self.assertRaises(SystemExit):
            bt.parse_days("funday")

    def test_until_stage_already_done_does_not_continue(self):
        run = Run.create(self.runs_dir, "x")
        run.p("inputs", "notes.md").write_text(NOTES)
        run_pipeline(run, self.cfg, until="research")
        self.assertTrue(run_pipeline(run, self.cfg, until="research"))
        self.assertFalse(run.is_done("script"))


if __name__ == "__main__":
    unittest.main()
