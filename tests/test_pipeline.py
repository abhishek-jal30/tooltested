import copy
import tempfile
import unittest
from pathlib import Path

from offline import offline_config
from ytpipe.media import have_ffmpeg
from ytpipe.pipeline import run_pipeline
from ytpipe.stages.edit import build_srt, srt_time
from ytpipe.state import Run

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

NOTES = "I tested three agents on real tickets. " * 25  # 175 words, above min_notes_words


def fresh_run(tmp):
    run = Run.create(Path(tmp), "test")
    run.p("inputs", "notes.md").write_text(NOTES)
    return run


class OfflineStages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = offline_config()
        self.run = fresh_run(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_notes_gate_blocks_script(self):
        self.run.p("inputs", "notes.md").write_text("too short")
        self.assertFalse(run_pipeline(self.run, self.cfg))
        self.assertTrue(self.run.is_done("research"))
        self.assertFalse(self.run.is_done("script"))
        self.assertEqual(self.run.status()["waiting"]["stage"], "script")

    def test_notes_gate_uses_configured_minimum(self):
        self.assertEqual(self.cfg["review"]["min_notes_words"], 150)  # the channel's real setting
        self.run.p("inputs", "notes.md").write_text("# questions do not count\n" + "word " * 149)
        self.assertFalse(run_pipeline(self.run, self.cfg))
        why = self.run.status()["waiting"]["why"]
        self.assertIn("150+ words, you have 149", why)
        self.run.p("inputs", "notes.md").write_text("word " * 150)
        run_pipeline(self.run, self.cfg, until="script")
        self.assertTrue(self.run.is_done("script"))

    def test_no_notes_mode_when_gates_off(self):
        from unittest import mock

        from ytpipe.stages import script
        self.cfg["review"].update(require_notes=False, require_demo=False)
        self.run.p("inputs", "notes.md").write_text("# only questions\n")
        run_pipeline(self.run, self.cfg, until="research")
        seen = {}

        class SpyLLM:
            def complete(self, system, prompt, mock=None, max_tokens=4096):
                seen.update(system=system, prompt=prompt)
                return mock
        with mock.patch.object(script, "get_llm", lambda cfg: SpyLLM()):
            self.assertTrue(run_pipeline(self.run, self.cfg, until="review"))
        self.assertIn("NO creator notes", seen["system"])
        self.assertIn("never invent", seen["system"])
        self.assertNotIn("Creator's notes", seen["prompt"])
        self.assertFalse(any(s["demo_needed"] for s in self.run.load("script.json")))

    def test_notes_are_used_when_present_even_with_gate_off(self):
        from unittest import mock

        from ytpipe.stages import script
        self.cfg["review"]["require_notes"] = False
        run_pipeline(self.run, self.cfg, until="research")
        seen = {}

        class SpyLLM:
            def complete(self, system, prompt, mock=None, max_tokens=4096):
                seen.update(system=system, prompt=prompt)
                return mock
        with mock.patch.object(script, "get_llm", lambda cfg: SpyLLM()):
            run_pipeline(self.run, self.cfg, until="script")
        self.assertIn("ONLY the creator's notes", seen["system"])
        self.assertIn("I tested three agents", seen["prompt"])

    def test_demo_gate_then_voice(self):
        self.assertFalse(run_pipeline(self.run, self.cfg))  # stops at review: demos missing
        self.assertEqual(self.run.status()["waiting"]["stage"], "review")
        for s in self.run.load("script.json"):
            if s["demo_needed"]:
                self.run.p("inputs", "demo", f"scene_{s['id']:02d}.mp4").write_bytes(b"x")
        run_pipeline(self.run, self.cfg, until="voice")
        timings = self.run.load("timings.json")
        self.assertEqual(len(timings), len(self.run.load("script.json")))
        self.assertTrue(all(t["duration"] > 0 for t in timings))
        self.assertAlmostEqual(timings[1]["start"], timings[0]["duration"], places=2)

    def test_upload_requires_approval(self):
        self.cfg["review"]["require_demo"] = False
        run_pipeline(self.run, self.cfg, until="voice")
        self.run.mark_done("visuals"); self.run.mark_done("edit"); self.run.mark_done("package")
        self.run.save("metadata.json", {"title": "t", "description_full": "d", "tags": []})
        self.assertFalse(run_pipeline(self.run, self.cfg))
        self.assertEqual(self.run.status()["waiting"]["stage"], "upload")
        self.assertFalse(self.run.p("upload.json").exists())
        self.run.p("approved.flag").write_text("approved")
        self.assertTrue(run_pipeline(self.run, self.cfg))
        self.assertTrue(self.run.load("upload.json")["dry_run"])

    def test_unicode_roundtrip_and_bom_notes(self):
        # Windows defaults to cp1252; LLM replies and notes often hold arrows, curly quotes, emoji.
        self.run.save("x.json", {"t": "AI agents → 10x? ✅ “quoted”"})
        self.assertEqual(self.run.load("x.json")["t"], "AI agents → 10x? ✅ “quoted”")
        self.run.p("inputs", "notes.md").write_bytes(("﻿" + "café → résumé " * 30).encode("utf-8"))
        from ytpipe.stages.script import read_notes
        self.assertTrue(read_notes(self.run).startswith("café → résumé"))

    def test_srt(self):
        self.assertEqual(srt_time(3725.5), "01:02:05,500")
        scenes = [{"narration": "one two three four"}]
        out = build_srt(scenes, [{"start": 0.0, "duration": 4.0}], chunk_words=2)
        self.assertIn("00:00:00,000 --> 00:00:02,000", out)
        self.assertIn("00:00:02,000 --> 00:00:04,000", out)


@unittest.skipUnless(HAVE_PIL and have_ffmpeg(), "needs Pillow and ffmpeg")
class FullRender(unittest.TestCase):
    def test_end_to_end_mock(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = offline_config()
            cfg["review"]["require_demo"] = False
            run = fresh_run(tmp)
            run_pipeline(run, cfg, until="package")
            self.assertTrue(run.p("final.mp4").exists())
            self.assertTrue(run.p("thumbnail.png").exists())


if __name__ == "__main__":
    unittest.main()
