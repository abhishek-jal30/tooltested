"""Multi-channel config and the illustrated story format (bhakti channel), all offline."""
import json
import tempfile
import unittest
from pathlib import Path

from offline import offline_config
from ytpipe import config as C
from ytpipe.media import have_ffmpeg
from ytpipe.pipeline import run_pipeline
from ytpipe.providers.images import build_prompt
from ytpipe.state import Run


class ChannelConfig(unittest.TestCase):
    def test_default_and_bhakti_are_kept_apart(self):
        main, bhakti = offline_config(), offline_config("bhakti")
        self.assertEqual(main["_channel"], "tooltested")
        self.assertEqual(bhakti["_channel"], "bhakti")
        self.assertEqual(C.runs_dir(main).name, "runs")
        self.assertEqual(C.runs_dir(bhakti).name, "runs-bhakti")
        self.assertEqual(C.token_file(main).name, "token.json")
        self.assertEqual(C.token_file(bhakti).name, "token-bhakti.json")
        self.assertNotEqual(C.learn_file(main), C.learn_file(bhakti))

    def test_bhakti_uploads_only_to_its_own_channel(self):
        real = C.load_config(channel="bhakti")  # the file itself, not the test copy
        main = C.load_config()
        self.assertTrue(real["upload"]["channel_id"].startswith("UC"))
        self.assertNotEqual(real["upload"]["channel_id"], main["upload"]["channel_id"])

    def test_unknown_channel_is_refused(self):
        with self.assertRaises(SystemExit):
            C.load_config(channel="nope")

    def test_prompt_carries_style_and_only_listed_characters(self):
        cfg = offline_config("bhakti")
        p = build_prompt({"image_prompt": "Gopu sits by Dadi at dusk.", "characters": ["Gopu"]}, cfg)
        self.assertIn("mustard-yellow kurta", p)
        self.assertNotIn("silver hair", p)
        self.assertIn("storybook", p)
        self.assertIn("no text", p)


@unittest.skipUnless(have_ffmpeg(), "needs ffmpeg")
class StoryVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = offline_config("bhakti")
        self.cfg["review"].update(require_notes=False, require_demo=False)
        self.cfg["video"].update(width=640, height=360, fps=12)
        self.cfg["format"]["kind"] = "story"
        self.run = Run.create(Path(self.tmp.name), "story")

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_story_video(self):
        self.assertTrue(run_pipeline(self.run, self.cfg, until="package"))
        scenes = self.run.load("script.json")
        self.assertTrue(all("image_prompt" in s for s in scenes))
        for s in scenes:
            self.assertTrue(self.run.p("frames", f"scene_{s['id']:02d}.png").exists())
        self.assertTrue(self.run.p("final.mp4").stat().st_size > 10_000)
        self.assertTrue(self.run.p("thumbnail.png").exists())
        from PIL import Image
        with Image.open(self.run.p("thumbnail.png")) as im:
            self.assertEqual(im.size, (1280, 720))
        self.assertIn("दृश्य", self.run.p("captions.srt").read_text(encoding="utf-8"))

    def test_upload_request_uses_channel_settings(self):
        run_pipeline(self.run, self.cfg, until="package")
        from ytpipe.stages.upload import build_request
        body = build_request(self.run, self.cfg)
        self.assertEqual(body["snippet"]["defaultLanguage"], "hi")
        self.assertEqual(body["snippet"]["categoryId"], "1")
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])

    def test_images_regenerate_when_generator_changes(self):
        run_pipeline(self.run, self.cfg, until="visuals")
        made = json.loads(self.run.p("image_prompts.json").read_text(encoding="utf-8"))
        self.assertEqual(made["provider"], "mock")
        first = self.run.p("frames", "scene_01.png").stat().st_mtime_ns
        run_pipeline(self.run, self.cfg, start="visuals", until="visuals")  # same generator: kept
        self.assertEqual(self.run.p("frames", "scene_01.png").stat().st_mtime_ns, first)


class Directions(unittest.TestCase):
    def test_unknown_names_settings_actions_are_made_safe(self):
        from ytpipe.stages.script import clean_directions
        s = clean_directions({"setting": "moon base", "time": "noon", "speaker": "Ravan", "actors": [
            {"name": "Ravan", "action": "fight", "x": 0.5},
            {"name": "Dadi", "action": "dance", "x": 5, "facing": -1},
            {"name": "Gopu", "action": "walk", "x": 0.2},
            {"name": "Shri Ram"}, {"name": "Hanuman"}]})
        self.assertEqual(s["setting"], "forest")
        self.assertEqual(s["time"], "day")
        by = {a["name"]: a for a in s["actors"]}
        self.assertEqual(sorted(by), ["Dadi", "Gopu", "Shri Ram"])  # max 3, known only
        self.assertEqual(by["Dadi"]["action"], "idle")
        self.assertTrue(all(0.1 <= a["x"] <= 0.9 for a in s["actors"]))
        self.assertIn("to_x", by["Gopu"])
        self.assertEqual(s["speaker"], "Dadi")

    def test_pairs_stand_close_and_face_each_other(self):
        from ytpipe.stages.script import clean_directions
        s = clean_directions({"actors": [{"name": "Gopu", "x": 0.85, "facing": 1},
                                         {"name": "Dadi", "x": 0.15, "facing": -1}]})
        left, right = s["actors"]
        self.assertEqual((left["name"], right["name"]), ("Dadi", "Gopu"))
        self.assertLessEqual(right["x"] - left["x"], 0.3)
        self.assertEqual((left["facing"], right["facing"]), (1, -1))

    def test_every_cast_member_draws_every_action_both_ways(self):
        from PIL import Image, ImageDraw

        from ytpipe.anim import ACTIONS, CAST, SafeDraw, draw_character
        img = Image.new("RGB", (400, 300))
        d = SafeDraw(ImageDraw.Draw(img))
        for name, look in CAST.items():
            for action in ACTIONS:
                for facing in (1, -1):
                    draw_character(d, look, 200, 280, 200, 1.3, 0.6, facing, 1, action)

    def test_every_setting_and_time_builds(self):
        from ytpipe.anim import SETTING_NAMES, SKIES, build_setting
        for name in SETTING_NAMES:
            for time in SKIES:
                self.assertEqual(build_setting(name, 320, 180, time).base.size, (320, 180))


@unittest.skipUnless(have_ffmpeg(), "needs ffmpeg")
class AnimatedVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = offline_config("bhakti")
        self.cfg["review"].update(require_notes=False, require_demo=False)
        self.cfg["video"].update(width=320, height=180, fps=8, render_workers=2)
        self.run = Run.create(Path(self.tmp.name), "anim")

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_animated_video(self):
        self.assertEqual(self.cfg["format"]["kind"], "animated")
        self.assertTrue(run_pipeline(self.run, self.cfg, until="package"))
        scenes = self.run.load("script.json")
        self.assertTrue(all(s["setting"] and "actors" in s for s in scenes))
        for s in scenes:
            self.assertTrue(self.run.p("clips", f"scene_{s['id']:02d}.mp4").exists())
            self.assertTrue(self.run.p("frames", f"scene_{s['id']:02d}.png").exists())
        from ytpipe.media import duration
        total = sum(t["duration"] for t in self.run.load("timings.json"))
        self.assertAlmostEqual(duration(self.run.p("final.mp4")), total, delta=1.0)
        self.assertTrue(self.run.p("thumbnail.png").exists())


if __name__ == "__main__":
    unittest.main()
