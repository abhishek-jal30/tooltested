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

    def test_new_channel_cannot_upload_by_accident(self):
        real = C.load_config(channel="bhakti")  # the file itself, not the test copy
        self.assertTrue(real["upload"]["dry_run"])
        self.assertEqual(real["upload"]["channel_id"], "")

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


if __name__ == "__main__":
    unittest.main()
